"""Zeta Gamma (R2): backtest the shrunk storm rate (with and without the reporting trend) against the county mean,
rolling origin 2016–2025; the 2026–2028 rates by type; card.

    python -m models.zeta_risk.zeta_gamma_storm_frequency.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import data as D, metrics as M, registry as R
from .model import KS, rate_forecast, season_counts

CODE, WID = 'Zeta Gamma', 'R2'
OUT = D.OUT / 'zeta_gamma'
DEVIATIONS = ["Damage dollars are not modeled, as the plan said: the county average is shown with a note that the top 1% of county-years hold most of the dollars."]


def main():
    OUT.mkdir(parents=True, exist_ok=True); t0 = time.time()
    counts = season_counts()
    variants = [(k, yt) for k in KS for yt in (False, True)]
    parts = {v: [] for v in variants}
    for Y in D.TEST_YEARS:
        truth = counts[counts.year.eq(Y)][['fips', 'crop', 'total', 'region']]
        for v in variants:
            f = rate_forecast(counts, Y - 1, v[0], v[1]).merge(truth, on=['fips', 'crop'])
            parts[v].append(f.assign(year=Y))
        print(f"storms   {Y}: " + '  '.join(f"k={k}{'+trend' if yt else ''} MAE {M.mae(parts[(k, yt)][-1].rate, parts[(k, yt)][-1].total):.3f}" for k, yt in [(0, False), (5, False), (5, True), (20, True)]) + f"  mean {M.mae(parts[(0, False)][-1].baseline, parts[(0, False)][-1].total):.3f}  {time.time() - t0:.0f} s", flush=True)
    res = {v: pd.concat(parts[v], ignore_index=True) for v in variants}
    mae = {v: M.mae(res[v].rate, res[v].total) for v in variants}
    best = min(mae, key=mae.get); p = res[best]
    s = {'n': int(len(p)), 'mae_model': mae[best], 'mae_baseline': M.mae(p.baseline, p.total), 'unit': 'reports per season', 'k': best[0], 'year_term': best[1],
         'mae_by_variant': {f"k={k}{'+trend' if yt else ''}": round(m, 4) for (k, yt), m in mae.items()}, 'mean_reports': float(p.total.mean())}
    s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
    scores = {'damaging reports per season': {'next season': s}}
    by_region = {'damaging reports per season': {'next season': {r: {'n': int(len(g)), 'skill': M.skill(M.mae(g.rate, g.total), M.mae(g.baseline, g.total))} for r, g in p.groupby('region')}}}
    print(f"pooled: n={s['n']:,} mean {s['mean_reports']:.2f} reports  MAE {s['mae_model']:.3f} (k={best[0]}{', +trend' if best[1] else ''}) vs county mean {s['mae_baseline']:.3f}  skill {s['skill']:+.0%}  serves {s['decision']}", flush=True)
    # 2026–2028: the served rate (or the mean), split by type with the county's own mix through 2025.
    f = rate_forecast(counts, D.LAST_YEAR, best[0], best[1])
    mix = counts.groupby(['fips', 'crop'])[[f'storm_{t}' for t in range(4)]].sum(); mix = mix.div(mix.sum(1).replace(0, np.nan), axis=0).fillna(0.25).reset_index()
    f = f.merge(mix, on=['fips', 'crop'])
    fc = pd.concat([f.assign(year=D.LAST_YEAR + h, h=h, served=s['decision']) for h in (1, 2, 3)], ignore_index=True)
    fc['total_served'] = np.where(fc.served.eq('model'), fc.rate, fc.baseline)
    for t in range(4):
        fc[f'storm_{t}'] = fc.total_served * fc[f'storm_{t}']
    fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(code=CODE, working_id=WID, family='Zeta · Risk and loss', name='Storm frequency', kind='stat',
        algorithm='A Poisson rate per county and crop window: the county\'s mean through the origin shrunk toward its climate region\'s, w = n/(n+k), k chosen on the backtest, with or without a national reporting-trend factor',
        target='Damaging storm reports (hail, wind, tornado, flood) in the county\'s crop window next season', grain='County × crop × season', horizon='1 season (2026; carried to 2027–2028)',
        features=['the county\'s own report count by season through the origin', 'its climate region\'s rate', 'the national yearly count (the reporting trend)'],
        method=f'k ∈ {KS}, with and without the trend factor; the best by MAE serves if it beats the county mean by 5%.', baseline='The county\'s own mean reports per season through the origin (what the app shows for 2026–2028).',
        test='MAE in reports per season, rolling origin 2016–2025, pooled over every county and crop window.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} county × crop × year rates; by type from the county\'s own mix.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
