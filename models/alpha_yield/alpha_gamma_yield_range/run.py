"""Alpha Gamma (Y2) end to end: quantile backtest per crop and horizon, pinball skill and coverage, forecasts, card.

    python -m models.alpha_yield.alpha_gamma_yield_range.run [--crops corn,soybeans]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import backtest as BT, blocks as B, data as D, metrics as M, registry as R
from .model import FEATURES, YieldRange, baseline_quantiles, past_anomalies, rows_for

CODE, WID = 'Alpha Gamma', 'Y2'
OUT = D.OUT / 'alpha_gamma'
ALPHAS = (0.1, 0.9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    crops, horizons = a.crops.split(','), [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    L, S, U = B.history(), B.place(), B.land_use()
    t0 = time.time()
    scores, by_region, preds_all, fc = {}, {}, [], []
    for crop in crops:
        hist = past_anomalies(crop, L)
        scores[crop], by_region[crop] = {}, {}
        for h in horizons:
            rows = rows_for(crop, L, S, U, h)
            parts = []
            for f in BT.season_folds(rows, h):
                m = YieldRange(ALPHAS).fit(f.train, h)
                lo, hi = m.predict_interval(f.test, h)
                blo, bhi = baseline_quantiles(hist[hist.year <= f.test_year - h], f.test, ALPHAS)
                parts.append(f.test[['fips', 'crop', 'target_year', 'y', 'region']].assign(h=h, lo=lo, hi=hi, blo=blo, bhi=bhi))
            p = pd.concat(parts, ignore_index=True)
            pin_m = (M.pinball(p.lo, p.y, ALPHAS[0]) + M.pinball(p.hi, p.y, ALPHAS[1])) / 2
            pin_b = (M.pinball(p.blo, p.y, ALPHAS[0]) + M.pinball(p.bhi, p.y, ALPHAS[1])) / 2
            s = {'n': int(p.y.notna().sum()), 'pinball_model': pin_m, 'pinball_baseline': pin_b, 'skill': M.skill(pin_m, pin_b),
                 'coverage': M.coverage(p.lo, p.hi, p.y), 'coverage_baseline': M.coverage(p.blo, p.bhi, p.y),
                 'width_model': float(np.nanmean(p.hi - p.lo)), 'width_baseline': float(np.nanmean(p.bhi - p.blo)), 'unit': '% of trend'}
            s['decision'] = M.decide(s['skill'])
            scores[crop][str(h)] = s
            by_region[crop][str(h)] = {r: {'n': int(g.y.notna().sum()), 'coverage': M.coverage(g.lo, g.hi, g.y), 'skill': M.skill((M.pinball(g.lo, g.y, .1) + M.pinball(g.hi, g.y, .9)) / 2, (M.pinball(g.blo, g.y, .1) + M.pinball(g.bhi, g.y, .9)) / 2)} for r, g in p.groupby('region')}
            preds_all.append(p)
            print(f"{crop:9s} h={h}  n={s['n']:,}  pinball {pin_m:.2f} vs {pin_b:.2f}  skill {s['skill']:+.0%}  coverage {s['coverage']:.2f} (baseline {s['coverage_baseline']:.2f})  width {s['width_model']:.0f} vs {s['width_baseline']:.0f} pts", flush=True)
            # Final: fit on everything known at 2025, predict the range for 2025+h for counties with a trend.
            m = YieldRange(ALPHAS).fit(rows[rows.y.notna()], h)
            at = rows[rows.year.eq(D.LAST_YEAR) & rows.expected.notna()]
            lo, hi = m.predict_interval(at, h)
            blo, bhi = baseline_quantiles(hist, at, ALPHAS)
            # Both bands go out; `served` says which one the app shows for this crop and horizon (the 5% rule).
            fc.append(pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': crop, 'year': D.LAST_YEAR + h, 'h': h, 'expected': at.expected.to_numpy(),
                                    'model_q10_pct': lo, 'model_q90_pct': hi, 'county_q10_pct': blo, 'county_q90_pct': bhi, 'served': s['decision']}))
    pd.concat(preds_all).to_parquet(OUT / 'backtest.parquet', index=False)
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    card = R.Card(
        code=CODE, working_id=WID, family='Alpha · Crop yield', name='Yield range', kind='ml',
        algorithm='Quantile gradient-boosted trees (LightGBM, objective=quantile, α = 0.1 and 0.9) with conformal calibration on the latest known year, one pair of models per crop, counties pooled',
        target='q10 and q90 of the yield anomaly (% of the served trailing trend) at T+h, h = 1, 2, 3', grain='County × crop × season', horizon='1, 2, 3 seasons',
        features=['L: volatility', 'L: seasons count', 'U: irrigated share', 'S: drought-prone share', 'S: soil water', 'S: NCCPI', 'S: lat, lon, climate region', 'horizon'],
        method=f'LightGBM {dict((k, v) for k, v in __import__("models.alpha_yield.alpha_gamma_yield_range.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; the anomaly is against the OLS trailing trend known at the origin, so the band sits around what Alpha Beta serves. Conformal step: the band is widened by the 80% quantile of max(lo − y, y − hi) on the latest answer year in the training rows.',
        baseline="The county's own empirical q10/q90 of past anomalies through the origin (≥ 5 seasons, else the crop's pooled quantiles).",
        test='Mean pinball loss over the two quantiles, rolling origin 2016–2025; realized coverage of the 80% band (target 0.80); band width.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet'), str(OUT / 'backtest.parquet')],
        notes=[f'{len(fc):,} ranges for 2026–2028.', f'Features: {FEATURES}'], seconds=time.time() - t0)
    R.save(card)
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
