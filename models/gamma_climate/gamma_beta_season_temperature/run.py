"""Gamma Beta (C1): backtest the shrunk warming trend against the flat mean for every crop window and target; forecasts; card.

    python -m models.gamma_climate.gamma_beta_season_temperature.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R
from .model import CONTINUOUS, COUNTS, TARGETS, backtest, predict_trend, table

CODE, WID = 'Gamma Beta', 'C1'
OUT = D.OUT / 'gamma_beta'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Monthly highs are not modeled yet; the plan listed them with the four season fields. Step 4a adds the monthly targets (PLAN § 5a #3)."
]
KS = (0, 6, 12, 24, 48)
UNIT = {'tavg_c': '°C', 'gdd': 'GDD', 'extreme_heat_days': 'days', 'hot_nights': 'nights'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    crops, horizons = a.crops.split(','), [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    S, season = B.place(), D.season()
    t0 = time.time(); scores, by_region, fc, chosen = {}, {}, [], {}
    for crop in crops:
        for tgt in TARGETS:
            key = f'{crop}:{tgt}'; scores[key], by_region[key] = {}, {}
            wide, fips, reg = table(crop, season, S, tgt)
            kind = 'poisson' if tgt in COUNTS else 'ols'
            # k is chosen on horizon 1 and kept for the others.
            res = {k: backtest(wide, reg, 1, k, kind) for k in KS}
            kbest = min(res, key=lambda k: M.mae(res[k].pred, res[k].y)); chosen[key] = kbest
            for h in horizons:
                p = res[kbest] if h == 1 else backtest(wide, reg, h, kbest, kind)
                s = {'n': len(p), 'mae_model': M.mae(p.pred, p.y), 'mae_baseline': M.mae(p.base, p.y), 'bias_model': M.bias(p.pred, p.y), 'bias_baseline': M.bias(p.base, p.y),
                     'unit': UNIT[tgt], 'k': kbest, 'mae_by_k': {str(k): M.mae(res[k].pred, res[k].y) for k in KS} if h == 1 else None}
                s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
                scores[key][str(h)] = s
                pr = p.assign(region=reg[p.row])
                by_region[key][str(h)] = {r: {'n': len(g), 'skill': M.skill(M.mae(g.pred, g.y), M.mae(g.base, g.y)), 'bias_baseline': M.bias(g.base, g.y)} for r, g in pr.groupby('region')}
                print(f"{crop:9s} {tgt:18s} h={h}  n={s['n']:,}  MAE {s['mae_model']:.2f} vs flat {s['mae_baseline']:.2f}  skill {s['skill']:+.0%}  bias {s['bias_model']:+.2f} vs {s['bias_baseline']:+.2f} {UNIT[tgt]}  k={kbest}", flush=True)
                pred, base, n = predict_trend(wide, reg, D.LAST_YEAR, h, kbest, kind)
                ok = np.isfinite(base)
                fc.append(pd.DataFrame({'fips': fips[ok], 'crop': crop, 'target': tgt, 'year': D.LAST_YEAR + h, 'h': h, 'trend': pred[ok], 'flat_mean': base[ok], 'served': s['decision']}))
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region, 'chosen_k': chosen}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Gamma · Season weather', name='Season temperature', kind='stat',
        algorithm='Per-county linear warming trend (OLS on year) for season mean temperature and GDD, Poisson log-linear trend for heat days and hot nights; each slope shrunk toward the climate region\'s median slope, w = n/(n+k)',
        target='Season tavg_c, gdd, extreme_heat_days, hot_nights for each crop window at T+h, h = 1, 2, 3', grain='County × crop window × season', horizon='1, 2, 3 seasons',
        features=['year (trend)', 'climate region (slope prior)'], method=f'k chosen per crop and target on horizon 1 from {KS} (k = 0 is the county\'s own slope, large k is the region\'s). Chosen: {chosen}. Rows with under 6 seasons get the region slope through their mean.',
        baseline='The flat mean of every season through the origin (what the app showed).', test='MAE and bias in the target\'s unit, rolling origin 2016–2025, pooled over the ten years.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} forecasts (county × crop × target × year) for 2026–2028; both the trend and the flat mean are written, `served` says which the app shows.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
