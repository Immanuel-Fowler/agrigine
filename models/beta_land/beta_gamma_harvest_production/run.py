"""Beta Gamma (L2): backtest the harvest ratio against the county mean ratio; derive production; card.

    python -m models.beta_land.beta_gamma_harvest_production.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import backtest as BT, blocks as B, data as D, metrics as M, registry as R
from .model import FEATURES, HarvestRatio, baseline_mean_ratio, expit, rows_for

CODE, WID = 'Beta Gamma', 'L2'
OUT = D.OUT / 'beta_gamma'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Production is a point value; the plan propagated a range through the yield, acreage and ratio intervals. Step 4a adds production_q10/q90 (PLAN § 5a #4)."
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    a = ap.parse_args()
    crops = a.crops.split(',')
    OUT.mkdir(parents=True, exist_ok=True)
    S, U, season = B.place(), B.land_use(), D.season()
    t0 = time.time(); scores, by_region, preds_all, fc = {}, {}, [], []
    for crop in crops:
        rows = rows_for(crop, U, S, season)
        # Season end: the test year's own weather is known, so horizon 0; folds by answer year as usual.
        r = BT.run_season_backtest(HarvestRatio, baseline_mean_ratio, rows.assign(target_year=rows.year + 1, year=rows.year), horizons=(1,))
        p = r.preds
        ratio_m, ratio_b, ratio_y = expit(p.pred), expit(p.base), expit(p.y)
        s = {'n': int(p.y.notna().sum()), 'mae_model': M.mae(ratio_m, ratio_y), 'mae_baseline': M.mae(ratio_b, ratio_y), 'unit': 'harvest ratio (0–1)'}
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
        low = ratio_y < 0.8
        s['n_abandonment'] = int(low.sum()); s['mae_model_abandonment'] = M.mae(ratio_m[low], ratio_y[low]); s['mae_baseline_abandonment'] = M.mae(ratio_b[low], ratio_y[low])
        scores[crop] = {'season_end': s}
        by_region[crop] = {'season_end': {reg: {'n': int(g.y.notna().sum()), 'skill': M.skill(M.mae(expit(g.pred), expit(g.y)), M.mae(expit(g.base), expit(g.y)))} for reg, g in p.groupby('region')}}
        preds_all.append(p.assign(crop=crop))
        print(f"{crop:9s} n={s['n']:,}  ratio MAE {s['mae_model']:.3f} vs mean {s['mae_baseline']:.3f}  skill {s['skill']:+.0%}  seasons under 0.8: {s['n_abandonment']:,} ({s['mae_model_abandonment']:.3f} vs {s['mae_baseline_abandonment']:.3f})", flush=True)
        # 2026–2028: the season's weather is unknown years out, so the served ratio is the county mean (the baseline);
        # the model's value is in season, once weather arrives. Production = Alpha Beta yield × Beta Beta acres × ratio.
        at = rows[rows.year.eq(D.LAST_YEAR)][['fips', 'ratio_mean']]
        fc.append(at.assign(crop=crop, ratio_served=at.ratio_mean.clip(0, 1), served='baseline'))
    pd.concat(preds_all).to_parquet(OUT / 'backtest.parquet', index=False)
    fc = pd.concat(fc)
    # Production for 2026–2028 from the sibling forecasts when they exist.
    try:
        y = pd.read_parquet(D.OUT / 'alpha_beta' / 'forecast.parquet'); acres = pd.read_parquet(D.OUT / 'beta_beta' / 'forecast.parquet')
        prod = y.merge(acres[['fips', 'crop', 'year', 'acres_model', 'acres_last', 'served']].rename(columns={'served': 'acres_served'}), on=['fips', 'crop', 'year'], how='inner').merge(fc[['fips', 'crop', 'ratio_served']], on=['fips', 'crop'], how='left')
        prod['acres_planted'] = np.where(prod.acres_served.eq('model'), prod.acres_model, prod.acres_last)
        prod['production'] = prod.yhat * prod.acres_planted * prod.ratio_served
        prod[['fips', 'crop', 'year', 'h', 'yhat', 'acres_planted', 'ratio_served', 'production']].to_parquet(OUT / 'production.parquet', index=False)
        note = f'{len(prod):,} production forecasts derived from Alpha Beta × Beta Beta × the served ratio.'
    except FileNotFoundError:
        note = 'Production not derived yet: Alpha Beta or Beta Beta forecasts missing.'
    fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Beta · Land use', name='Harvest ratio and production', kind='ml',
        algorithm='Gradient-boosted trees (LightGBM) on the logit of harvested ÷ planted acres; production is yield × planted acres × ratio, never fitted',
        target='logit(acres_harvested / acres_planted) at season end; production = yield × harvested acres', grain='County × crop × season', horizon='Season end (with the season\'s weather); 1–3 seasons use the county mean ratio',
        features=FEATURES, method='Season drought (mean DSCI, weeks in D2+), heat days, heavy-rain days, rain anomaly, irrigated share, the county\'s mean ratio through the prior season, drought-prone share, climate region.',
        baseline="The county's mean harvest ratio through the previous season.", test='MAE on the ratio, rolling origin 2016–2025; separately on seasons that ended under 0.8 (abandonment).',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet'), str(OUT / 'production.parquet')], notes=[note], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {note}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
