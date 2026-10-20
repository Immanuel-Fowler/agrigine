"""Gamma Gamma (C2): backtest the county's rain quantiles (neighbor-pooled when thin) against the plain county quantiles and
a LightGBM quantile challenger; forecasts; card.

    python -m models.gamma_climate.gamma_gamma_rain_distribution.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R, trend as T
from .model import ALPHAS, K_NEIGHBORS, THIN, RainQuantiles, challenger_rows, neighbors, quantiles_through

CODE, WID = 'Gamma Gamma', 'C2'
OUT = D.OUT / 'gamma_gamma'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Thin counties pool their 4 nearest neighbors with equal weights; the plan said inverse-distance weights. Every county has 20 seasons from 2020 on, so the pooling only affects the early backtest folds."
]
YEARS = np.array(D.YEARS)


def pin(q, y):
    return float(np.mean([M.pinball(q[:, i], y, a) for i, a in enumerate(ALPHAS)]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    crops, horizons = a.crops.split(','), [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    S, season = B.place(), D.season()
    t0 = time.time(); scores, by_region, fc = {}, {}, []
    for crop in crops:
        scores[crop], by_region[crop] = {}, {}
        s_ = season[season.crop.eq(crop)][['fips', 'year', 'precip_mm']]
        wide, fips = T.wide_table(s_, 'precip_mm', D.YEARS)
        nb = neighbors(S, fips)
        reg = S.set_index('fips').reindex(fips).region.to_numpy()
        for h in horizons:
            parts = []
            for Y in D.TEST_YEARS:
                through = Y - h; j = int(np.where(YEARS == Y)[0][0])
                own, n = quantiles_through(wide, through, None); pooled, _ = quantiles_through(wide, through, nb)
                # Challenger: trained on every (county, origin ≤ through − h) with a known answer.
                tr = pd.concat([challenger_rows(wide, fips, S, t, h) for t in range(D.YEARS[0] + 5, through - h + 1)])
                te = challenger_rows(wide, fips, S, through, h)
                ch = RainQuantiles().fit(tr[tr.y.notna()]).predict(te)
                y = wide[:, j]; ok = np.isfinite(y) & np.isfinite(own[:, 1])
                parts.append(pd.DataFrame({'fips': fips[ok], 'region': reg[ok], 'target_year': Y, 'y': y[ok], 'n_through': n[ok],
                                           'own10': own[ok, 0], 'own50': own[ok, 1], 'own90': own[ok, 2], 'pool10': pooled[ok, 0], 'pool50': pooled[ok, 1], 'pool90': pooled[ok, 2],
                                           'ch10': ch[ok, 0], 'ch50': ch[ok, 1], 'ch90': ch[ok, 2]}))
            p = pd.concat(parts, ignore_index=True)
            own = p[['own10', 'own50', 'own90']].to_numpy(); pool = p[['pool10', 'pool50', 'pool90']].to_numpy(); ch = p[['ch10', 'ch50', 'ch90']].to_numpy()
            s = {'n': len(p), 'pinball_model': pin(pool, p.y), 'pinball_baseline': pin(own, p.y), 'pinball_challenger': pin(ch, p.y),
                 'coverage': M.coverage(pool[:, 0], pool[:, 2], p.y), 'coverage_baseline': M.coverage(own[:, 0], own[:, 2], p.y), 'coverage_challenger': M.coverage(ch[:, 0], ch[:, 2], p.y),
                 'mae_median_model': M.mae(pool[:, 1], p.y), 'mae_median_baseline': M.mae(own[:, 1], p.y), 'mae_median_challenger': M.mae(ch[:, 1], p.y),
                 'share_thin': float((p.n_through < THIN).mean()), 'unit': 'mm'}
            s['skill'] = M.skill(s['pinball_model'], s['pinball_baseline']); s['skill_challenger'] = M.skill(s['pinball_challenger'], s['pinball_baseline'])
            s['decision'] = M.decide(s['skill'])
            scores[crop][str(h)] = s
            by_region[crop][str(h)] = {r: {'n': len(g), 'skill': M.skill(pin(g[['pool10', 'pool50', 'pool90']].to_numpy(), g.y), pin(g[['own10', 'own50', 'own90']].to_numpy(), g.y)),
                                           'coverage': M.coverage(g.pool10, g.pool90, g.y)} for r, g in p.groupby('region')}
            print(f"{crop:9s} h={h}  n={s['n']:,}  pinball pooled {s['pinball_model']:.1f} vs own {s['pinball_baseline']:.1f} (skill {s['skill']:+.0%}; thin share {s['share_thin']:.0%})  challenger {s['pinball_challenger']:.1f} ({s['skill_challenger']:+.0%})  coverage {s['coverage']:.2f} / {s['coverage_baseline']:.2f} / {s['coverage_challenger']:.2f}", flush=True)
            if h == 1:
                p.to_parquet(OUT / f'backtest_{crop}.parquet', index=False)
        # Forecast: the record through 2025 for 2026–2028 (the distribution does not move with the horizon).
        own, n = quantiles_through(wide, D.LAST_YEAR, None); pooled, _ = quantiles_through(wide, D.LAST_YEAR, nb)
        ok = np.isfinite(own[:, 1])
        for h in horizons:
            fc.append(pd.DataFrame({'fips': fips[ok], 'crop': crop, 'year': D.LAST_YEAR + h, 'h': h, 'p10_mm': pooled[ok, 0], 'p50_mm': pooled[ok, 1], 'p90_mm': pooled[ok, 2],
                                    'own_p10_mm': own[ok, 0], 'own_p50_mm': own[ok, 1], 'own_p90_mm': own[ok, 2], 'n_seasons': n[ok], 'served': scores[crop][str(h)]['decision']}))
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Gamma · Season weather', name='Season rainfall distribution', kind='stat',
        algorithm=f'Empirical p10/p50/p90 of the county\'s own season rainfall; a county with under {THIN} seasons pools its {K_NEIGHBORS} nearest counties. LightGBM quantile challenger (lat, lon, region, trailing mean and sd, last 1 and 3 seasons, year) backtested for the record',
        target='p10, p50, p90 of season precip_mm for each crop window at T+h, h = 1, 2, 3', grain='County × crop window × season', horizon='1, 2, 3 seasons (the distribution is the same at every horizon)',
        features=['county rainfall record through the origin', f'{K_NEIGHBORS} nearest counties when thin'], method='Quantiles are of every season ≤ origin; the pooled version concatenates the neighbors\' seasons before taking quantiles. The challenger is one LightGBM per quantile with min_data_in_leaf 200, 300 trees, learning rate 0.05.',
        baseline='The county\'s own empirical quantiles (no pooling).', test='Mean pinball loss over the three quantiles, rolling origin 2016–2025; coverage of the p10–p90 band (target 0.80); MAE of the median.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} distributions for 2026–2028. Rain has no year-to-year memory at the county scale: the challenger\'s skill is the evidence, see skill_challenger in scores.json.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
