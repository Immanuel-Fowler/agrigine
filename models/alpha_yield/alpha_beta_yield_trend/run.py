"""Alpha Beta (Y1) end to end: backtest per crop and horizon, pick k, write the card, the forecasts and the outputs.

    python -m models.alpha_yield.alpha_beta_yield_trend.run [--crops corn,soybeans] [--k 3,6,9,12]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import backtest as BT, blocks as B, data as D, metrics as M, registry as R
from .model import YieldTrend, baseline_expanding_mean, baseline_ols_trend, huber_lines, rows_for

CODE, WID = 'Alpha Beta', 'Y1'
OUT = D.OUT / 'alpha_beta'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "The shrinkage weight was n/(n+k) alone; the plan had soil and irrigation modulating it. Tested (test_modulated_shrinkage.py): the best modulated variant beats the plain OLS line by +2.7% corn, +0.7% soybeans, +1.2% wheat, +0.2% sorghum, +0.9% cotton, −1.2% rice; none reaches the 5% that would replace it, so the plain line serves."
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--k', default='3,6,9,12')
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    crops, ks, horizons = a.crops.split(','), [float(x) for x in a.k.split(',')], [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    L = B.history()
    t0 = time.time()
    scores, by_region, chosen, preds_all, notes = {}, {}, {}, [], []
    for crop in crops:
        rows = rows_for(crop, L, 1)
        lines = huber_lines(crop, L)
        # Candidates: the plain OLS trailing trend, and the robust line with each shrinkage k. Picked on horizon 1
        # (the most data) by MAE; a candidate must beat plain OLS by 5% to replace it.
        cands = [('ols', None)] + [('huber', k) for k in ks]
        res = {}
        for variant, k in cands:
            r = BT.run_season_backtest(lambda v=variant, k=k: YieldTrend(k or 0, crop, lines, v), baseline_expanding_mean, rows, horizons=(1,))
            res[(variant, k)] = r.scores['1']['mae_model']
        ols_mae = res[('ols', None)]
        best = min(res, key=res.get)
        if best[0] == 'huber' and M.skill(res[best], ols_mae) < M.MIN_GAIN:
            best = ('ols', None)
        chosen[crop] = {'variant': best[0], 'k': best[1], 'mae_h1': {f'{v}{"" if k is None else f"_k{k:g}"}': round(m, 3) for (v, k), m in res.items()}}
        scores[crop], by_region[crop] = {}, {}
        for h in horizons:
            rows_h = rows_for(crop, L, h)
            r = BT.run_season_backtest(lambda: YieldTrend(chosen[crop]['k'] or 0, crop, lines, chosen[crop]['variant']), baseline_expanding_mean, rows_h, horizons=(h,))
            s = r.scores[str(h)]
            # The second baseline: the plain OLS trend on the same rows. Thin = counties with under 10 seasons at the origin.
            lk = L[['fips', 'crop', 'year', 'trend_level', 'trend_slope', 'mean_through', 'state_slope', 'n_through']]
            pr = r.preds.assign(year=r.preds.target_year - h).merge(lk, on=['fips', 'crop', 'year'], how='left')
            ols = baseline_ols_trend(None, pr)
            s['mae_ols_trend'] = M.mae(ols, pr.y); s['skill_vs_ols'] = M.skill(s['mae_model'], s['mae_ols_trend'])
            thin = pr[pr.n_through < 10]
            s['mae_model_thin'] = M.mae(thin.pred, thin.y); s['mae_ols_thin'] = M.mae(baseline_ols_trend(None, thin), thin.y); s['n_thin'] = int(thin.y.notna().sum())
            s['unit'] = D.YIELD_UNIT[crop]; s['variant'] = chosen[crop]['variant']; s['k'] = chosen[crop]['k']
            scores[crop][str(h)] = s; by_region[crop][str(h)] = r.by_region.get(str(h), {})
            preds_all.append(r.preds.assign(crop=crop))
            print(f"{crop:9s} h={h}  n={s['n']:,}  MAE model {s['mae_model']:.2f}  mean {s['mae_baseline']:.2f}  ols {s['mae_ols_trend']:.2f}  skill {s['skill']:+.0%} (vs ols {s['skill_vs_ols']:+.0%})  thin: {s['mae_model_thin']:.2f} vs ols {s['mae_ols_thin']:.2f}  {chosen[crop]['variant']} k={chosen[crop]['k']}", flush=True)
    pd.concat(preds_all).to_parquet(OUT / 'backtest.parquet', index=False)

    # Final forecasts from origin 2025 for 2026-2028, every county and crop with at least 5 reported seasons.
    fc = []
    for crop in crops:
        rows = rows_for(crop, L, 1)
        m = YieldTrend(chosen[crop]['k'] or 0, crop, huber_lines(crop, L), chosen[crop]['variant']).fit(rows, 1)
        at = rows[rows.year.eq(D.LAST_YEAR) & (rows.n_through >= 5)]
        for h in horizons:
            yhat = m.predict(at, h)
            fc.append(pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': crop, 'year': D.LAST_YEAR + h, 'h': h, 'yhat': yhat}))
    fc = pd.concat(fc)
    fc = fc[np.isfinite(fc.yhat)]
    fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region, 'k': chosen}, indent=1))
    card = R.Card(
        code=CODE, working_id=WID, family='Alpha · Crop yield', name='Yield trend, 1–3 seasons ahead', kind='stat',
        algorithm="Robust linear regression (Huber loss) on year over the last 15 reported seasons, with empirical-Bayes shrinkage of each county's slope toward its state's median slope",
        target='yield_per_acre[county, crop, T+h], h = 1, 2, 3, all six crops', grain='County × crop × season', horizon='1, 2, 3 seasons',
        features=['L: trailing trend level and slope', 'L: reported seasons count', 'L: state median slope', 'L: expanding mean'],
        method=f'Candidates per crop: the plain OLS trailing trend, and the Huber line with slope = w·county + (1−w)·state, w = n/(n+k), k in {ks}. The robust variant serves only where it beats plain OLS by 5% on horizon 1. Chosen: { {c: v["variant"] + ("" if v["k"] is None else f" k={v[chr(107)]:g}") for c, v in chosen.items()} }. Counties under 6 seasons: state slope through their mean.',
        baseline="County expanding mean (what the app showed); also the plain OLS trailing trend (the hackathon's county_trend), reported as skill_vs_ols.",
        test='MAE in crop units, rolling origin 2016–2025, pooled; separately for counties with fewer than 10 seasons (mae_model_thin vs mae_ols_thin).',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet'), str(OUT / 'backtest.parquet')],
        notes=[f'{len(fc):,} forecasts for 2026–2028 across {fc.fips.nunique():,} counties.'] + [f'{c}: horizon-1 MAE by candidate {v["mae_h1"]}' for c, v in chosen.items()], deviations=DEVIATIONS, seconds=time.time() - t0)
    R.save(card)
    print(f'card → {OUT / "card.json"}; {len(fc):,} forecasts; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
