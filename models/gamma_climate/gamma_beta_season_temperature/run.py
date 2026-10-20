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
    "Monthly targets added on 2026-10-20 (PLAN § 5a #3): the monthly mean high on the shrunk warming trend; monthly rain as the record's distribution rather than a trend, since rain carries no usable trend at the county scale (Gamma Gamma)."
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
    # Monthly targets (PLAN § 5a #3), county-wide: the monthly mean daily high on the same shrunk warming trend, and the
    # monthly rain as the record's distribution (the median served, p10/p90 kept), against the flat mean the app showed.
    from models.common import trend as T
    mo = D.monthly(); fips_all = np.array(sorted(mo.fips.unique())); reg_all = S.set_index('fips').reindex(fips_all).region.to_numpy()
    for m in range(1, 13):
        sub = mo[mo.month.eq(m)]
        key = f'all:tmax_m{m}'; scores[key], by_region[key] = {}, {}
        wide, fips = T.wide_table(sub[['fips', 'year', 'tmax_mean_c']], 'tmax_mean_c', D.YEARS); reg = S.set_index('fips').reindex(fips).region.to_numpy()
        res = {k: backtest(wide, reg, 1, k, 'ols') for k in KS}
        kbest = min(res, key=lambda k: M.mae(res[k].pred, res[k].y)); chosen[key] = kbest
        for h in horizons:
            p = res[kbest] if h == 1 else backtest(wide, reg, h, kbest, 'ols')
            s = {'n': len(p), 'mae_model': M.mae(p.pred, p.y), 'mae_baseline': M.mae(p.base, p.y), 'bias_model': M.bias(p.pred, p.y), 'bias_baseline': M.bias(p.base, p.y), 'unit': '°C', 'k': kbest}
            s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill']); scores[key][str(h)] = s
            pr = p.assign(region=reg[p.row]); by_region[key][str(h)] = {r: {'n': len(g), 'skill': M.skill(M.mae(g.pred, g.y), M.mae(g.base, g.y))} for r, g in pr.groupby('region')}
            pred, base, n = predict_trend(wide, reg, D.LAST_YEAR, h, kbest, 'ols'); ok = np.isfinite(base)
            fc.append(pd.DataFrame({'fips': fips[ok], 'crop': 'all', 'target': f'tmax_m{m}', 'year': D.LAST_YEAR + h, 'h': h, 'trend': pred[ok], 'flat_mean': base[ok], 'served': s['decision']}))
        key = f'all:rain_m{m}'; scores[key], by_region[key] = {}, {}
        wide, fips = T.wide_table(sub[['fips', 'year', 'rain_mm']], 'rain_mm', D.YEARS); reg = S.set_index('fips').reindex(fips).region.to_numpy()
        YEARS_ = np.array(D.YEARS)
        for h in horizons:
            parts = []
            for Y in D.TEST_YEARS:
                j = int(np.where(YEARS_ == Y)[0][0]); mask = (YEARS_ <= Y - h)[None, :] & np.isfinite(wide); v = np.where(mask, wide, np.nan)
                with np.errstate(invalid='ignore'):
                    med = np.nanmedian(v, 1); mean = np.nanmean(v, 1)
                y = wide[:, j]; ok = np.isfinite(y) & np.isfinite(mean)
                parts.append(pd.DataFrame({'row': np.where(ok)[0], 'y': y[ok], 'pred': med[ok], 'base': mean[ok]}))
            p = pd.concat(parts, ignore_index=True)
            s = {'n': len(p), 'mae_model': M.mae(p.pred, p.y), 'mae_baseline': M.mae(p.base, p.y), 'bias_model': M.bias(p.pred, p.y), 'bias_baseline': M.bias(p.base, p.y), 'unit': 'mm'}
            s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill']); scores[key][str(h)] = s
            pr = p.assign(region=reg[p.row]); by_region[key][str(h)] = {r: {'n': len(g), 'skill': M.skill(M.mae(g.pred, g.y), M.mae(g.base, g.y))} for r, g in pr.groupby('region')}
            with np.errstate(invalid='ignore'):
                q = np.nanquantile(wide, [0.1, 0.5, 0.9], axis=1); mean = np.nanmean(wide, 1)
            ok = np.isfinite(mean)
            fc.append(pd.DataFrame({'fips': fips[ok], 'crop': 'all', 'target': f'rain_m{m}', 'year': D.LAST_YEAR + h, 'h': h, 'trend': q[1][ok], 'flat_mean': mean[ok], 'p10': q[0][ok], 'p90': q[2][ok], 'served': s['decision']}))
        print(f"month {m:2d}: tmax trend skill h=1 {scores[f'all:tmax_m{m}']['1']['skill']:+.0%} (bias flat {scores[f'all:tmax_m{m}']['1']['bias_baseline']:+.2f} °C, k={chosen[f'all:tmax_m{m}']}); rain median vs mean {scores[f'all:rain_m{m}']['1']['skill']:+.0%}", flush=True)
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region, 'chosen_k': chosen}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Gamma · Season weather', name='Season temperature', kind='stat',
        algorithm='Per-county linear warming trend (OLS on year) for season mean temperature and GDD, Poisson log-linear trend for heat days and hot nights; each slope shrunk toward the climate region\'s median slope, w = n/(n+k)',
        target='Season tavg_c, gdd, extreme_heat_days, hot_nights for each crop window, and the monthly mean high (trend) and monthly rain (the record\'s median, p10/p90 kept) county-wide, at T+h, h = 1, 2, 3', grain='County × crop window × season', horizon='1, 2, 3 seasons',
        features=['year (trend)', 'climate region (slope prior)'], method=f'k chosen per crop and target on horizon 1 from {KS} (k = 0 is the county\'s own slope, large k is the region\'s). Chosen: {chosen}. Rows with under 6 seasons get the region slope through their mean.',
        baseline='The flat mean of every season through the origin (what the app showed).', test='MAE and bias in the target\'s unit, rolling origin 2016–2025, pooled over the ten years.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} forecasts (county × crop × target × year) for 2026–2028; both the trend and the flat mean are written, `served` says which the app shows.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
