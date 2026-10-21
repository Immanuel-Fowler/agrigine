"""Beta Delta (L3): backtest the drift and ridge candidates for the irrigated share against the last value; forecasts; card.

    python -m models.beta_land.beta_delta_irrigated_share.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import backtest as BT, data as D, metrics as M, registry as R
from .model import FEATURES, IrrigatedShare, baseline_last, rows_for

CODE, WID = 'Beta Delta', 'L3'
OUT = D.OUT / 'beta_delta'
DEVIATIONS = ["The LightGBM challenger the plan allowed is not run: with a slowly moving 0–1 share and a last-value baseline the ridge line is the fair test of whether anything moves it."]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--crops', default=','.join(D.CROPS)); ap.add_argument('--horizons', default='1,2,3'); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); t0 = time.time()
    scores, by_region, fc, chosen = {}, {}, [], {}
    for crop in a.crops.split(','):
        scores[crop], by_region[crop] = {}, {}
        for h in [int(x) for x in a.horizons.split(',')]:
            rows = rows_for(crop, h)
            if rows.y.notna().sum() < 100:
                continue
            res = {v: BT.run_season_backtest(lambda v=v: IrrigatedShare(v), baseline_last, rows, horizons=(h,)) for v in ('drift', 'ridge')}
            best = min(res, key=lambda v: res[v].scores[str(h)]['mae_model'])
            if best == 'ridge' and M.skill(res['ridge'].scores[str(h)]['mae_model'], res['drift'].scores[str(h)]['mae_model']) < M.MIN_GAIN:
                best = 'drift'
            s = res[best].scores[str(h)]; s['variant'] = best; s['unit'] = 'share (0–1)'; s['mae_drift'] = res['drift'].scores[str(h)]['mae_model']; s['mae_ridge'] = res['ridge'].scores[str(h)]['mae_model']
            scores[crop][str(h)] = s; by_region[crop][str(h)] = res[best].by_region.get(str(h), {}); chosen[f'{crop}@{h}'] = best
            print(f"{crop:9s} h={h}  n={s['n']:,}  MAE {s['mae_model']:.4f} vs last {s['mae_baseline']:.4f}  skill {s['skill']:+.0%}  drift {s['mae_drift']:.4f} ridge {s['mae_ridge']:.4f} → {best} {s['decision']}", flush=True)
            m = IrrigatedShare(best).fit(rows[rows.y.notna()], h); at = rows[rows.year.eq(D.LAST_YEAR)]
            if not len(at):
                continue
            fc.append(pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': crop, 'year': D.LAST_YEAR + h, 'h': h, 'share_last': at.share_t0.to_numpy(), 'share_model': m.predict(at, h), 'served': s['decision']}))
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region, 'chosen': chosen}, indent=1))
    R.save(R.Card(code=CODE, working_id=WID, family='Beta · Land use', name='Irrigated share', kind='stat',
        algorithm='Last value plus the state\'s last change, or a ridge line on the county\'s last two shares, the state\'s change and the soil; the ridge serves only where it beats the drift by 5%',
        target='irrigated_share[county, crop, T+h], h = 1, 2, 3', grain='County × crop × season', horizon='1, 2, 3 seasons', features=FEATURES,
        method=f'Chosen per crop × horizon: {chosen}.', baseline='The last reported share.', test='MAE on the share, rolling origin 2016–2025.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} forecasts for 2026–2028.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
