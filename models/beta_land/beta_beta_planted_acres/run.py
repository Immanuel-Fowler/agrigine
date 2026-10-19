"""Beta Beta (L1): backtest ridge and LightGBM on log acreage changes against persistence; forecasts; card.

    python -m models.beta_land.beta_beta_planted_acres.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import backtest as BT, blocks as B, data as D, metrics as M, registry as R
from .model import FEATURES, PlantedAcres, baseline_last, rows_for

CODE, WID = 'Beta Beta', 'L1'
OUT = D.OUT / 'beta_beta'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    crops, horizons = a.crops.split(','), [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    L, S, U, season = B.history(), B.place(), B.land_use(), D.season()
    t0 = time.time(); scores, by_region, preds_all, fc, chosen = {}, {}, [], [], {}
    for crop in crops:
        scores[crop], by_region[crop] = {}, {}
        for h in horizons:
            rows = rows_for(crop, U, L, S, season, h)
            res = {}
            for v in ('ridge', 'lgbm'):
                res[v] = BT.run_season_backtest(lambda v=v: PlantedAcres(v), baseline_last, rows, horizons=(h,))
            best = min(res, key=lambda v: res[v].scores[str(h)]['mae_model'])
            # The challenger only replaces ridge when it wins by 5%.
            if best == 'lgbm' and M.skill(res['lgbm'].scores[str(h)]['mae_model'], res['ridge'].scores[str(h)]['mae_model']) < M.MIN_GAIN:
                best = 'ridge'
            r = res[best]; s = r.scores[str(h)]
            # MAE in log acres is a relative error; report the acres error too.
            p = r.preds.merge(rows[['fips', 'target_year', 'log_acres']], on=['fips', 'target_year'], how='left')
            acres = np.exp(p.log_acres)
            s['mae_acres_model'] = M.mae(acres * np.exp(p.pred), acres * np.exp(p.y)); s['mae_acres_baseline'] = M.mae(acres, acres * np.exp(p.y))
            s['mape_model'] = float(np.nanmean(np.abs(np.exp(p.pred - p.y) - 1))) * 100; s['mape_baseline'] = float(np.nanmean(np.abs(np.exp(-p.y) - 1))) * 100
            s['variant'] = best; s['unit'] = 'log acres (relative error)'
            s['mae_ridge'], s['mae_lgbm'] = res['ridge'].scores[str(h)]['mae_model'], res['lgbm'].scores[str(h)]['mae_model']
            scores[crop][str(h)] = s; by_region[crop][str(h)] = r.by_region.get(str(h), {}); chosen[f'{crop}@{h}'] = best
            preds_all.append(r.preds.assign(crop=crop))
            print(f"{crop:9s} h={h}  n={s['n']:,}  MAE log {s['mae_model']:.3f} vs last {s['mae_baseline']:.3f}  skill {s['skill']:+.0%}  ridge {s['mae_ridge']:.3f} lgbm {s['mae_lgbm']:.3f} → {best}  acres MAE {s['mae_acres_model']:,.0f} vs {s['mae_acres_baseline']:,.0f}", flush=True)
            m = PlantedAcres(best).fit(rows[rows.y.notna()], h)
            at = rows[rows.year.eq(D.LAST_YEAR)]
            d = m.predict(at, h)
            fc.append(pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': crop, 'year': D.LAST_YEAR + h, 'h': h, 'acres_last': np.exp(at.log_acres.to_numpy()),
                                    'acres_model': np.exp(at.log_acres.to_numpy() + d), 'served': s['decision']}))
    pd.concat(preds_all).to_parquet(OUT / 'backtest.parquet', index=False)
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region, 'chosen': chosen}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Beta · Land use', name='Planted acres', kind='stat',
        algorithm='Ridge regression on log changes in planted acres; a LightGBM (L1 loss) challenger replaces it only where it wins by 5%',
        target='log(acres_planted[T+h] / acres_planted[T]), h = 1, 2, 3', grain='County × crop × season', horizon='1, 2, 3 seasons',
        features=FEATURES, method=f'Features: last two log changes, the county\'s crop mix, the state\'s acreage change, yield anomaly, harvest ratio, irrigated share and DSCI at the origin, log acres, climate region, horizon. Chosen variant per crop × horizon: {chosen}.',
        baseline='Last reported value (no change).', test='MAE on log acres (a relative error), rolling origin 2016–2025; also MAE in acres and mean absolute percentage error.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} acreage forecasts for 2026–2028.'], seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
