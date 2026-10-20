"""Theta Alpha (P1): the county-as-evidence farm model on the sample farms, leave-one-season-out, against the farm
average, the hackathon's ratio model and the farm's own trend; also scores the model at fixed weights (Theta Beta's
slider positions) so Theta Beta's card can say what a moved slider costs.

    python -m models.theta_farm.theta_alpha_farm_yield.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import data as D, metrics as M, registry as R
from .model import K_GRID, N_FARMS, fit_county_evidence, own_trend_loo, ratio_model_loo, sample_farms

CODE, WID = 'Theta Alpha', 'P1'
OUT = D.OUT / 'theta_alpha'
SLIDER = [0.0, 0.25, 0.5, 0.75, 1.0]
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "No real farm records exist in the open data, so the test farms are made from county records (a farm ratio, a drift and 8% noise on the county's reported yields). The numbers say how the formulas behave; a real farm's gain will differ. The hierarchical Bayesian challenger is not built.",
    "By the decision of 2026-10-20 the county forecast is evidence, not the answer: an input to the farm's own model and a prior with a tested weight; the farm's own record stays primary.",
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    farms = sample_farms()
    rows = []
    for f in farms:
        r = f['rows']
        ev = fit_county_evidence(r); rat = ratio_model_loo(r); own = own_trend_loo(r) if len(r) >= 5 else {'mae': np.nan}
        rec = {'fips': f['fips'], 'crop': f['crop'], 'n': len(r), 'k': ev['k'], 'w': ev['w_tested'], 'mae_model': ev['mae'], 'mae_baseline': ev['baselineMae'], 'mae_ratio': rat['mae'], 'mae_own_trend': own['mae']}
        for s in SLIDER:
            rec[f'mae_w{int(s * 100)}'] = fit_county_evidence(r, slider=s)['slider_mae']
        rows.append(rec)
    p = pd.DataFrame(rows); p.to_parquet(OUT / 'backtest.parquet', index=False)
    scores, by_region = {}, {}
    groups = {'all farms': p, '3–7 seasons': p[p.n <= 7], '8–14 seasons': p[(p.n >= 8) & (p.n <= 14)], '15+ seasons': p[p.n >= 15]}
    for lab, g in groups.items():
        if not len(g):
            continue
        s = {'n': int(len(g)), 'seasons': int(g.n.sum()), 'mae_model': float(g.mae_model.mean()), 'mae_baseline': float(g.mae_baseline.mean()), 'mae_ratio': float(g.mae_ratio.mean()), 'mae_own_trend': float(np.nanmean(g.mae_own_trend)),
             'median_w': float(g.w.median()), 'k_counts': {str(k): int((g.k == k).sum()) for k in K_GRID}, 'unit': 'bu/ac or lb/ac (crop units)'}
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['skill_vs_ratio'] = M.skill(s['mae_model'], s['mae_ratio']); s['decision'] = M.decide(s['skill'])
        s['mae_by_slider'] = {f'{int(w * 100)}% on the farm': float(g[f'mae_w{int(w * 100)}'].mean()) for w in SLIDER}
        scores['farm yield'] = scores.get('farm yield', {}); scores['farm yield'][lab] = s
        print(f"{lab:13s} farms={s['n']:,}  MAE model {s['mae_model']:.2f} vs farm average {s['mae_baseline']:.2f} (skill {s['skill']:+.0%}), vs ratio {s['mae_ratio']:.2f} ({s['skill_vs_ratio']:+.0%}), own trend {s['mae_own_trend']:.2f}; median w {s['median_w']:.2f}; by slider {{{', '.join(f'{k}: {v:.2f}' for k, v in s['mae_by_slider'].items())}}}", flush=True)
    by_crop = {c: {'n': int(len(g)), 'skill': M.skill(float(g.mae_model.mean()), float(g.mae_baseline.mean())), 'skill_vs_ratio': M.skill(float(g.mae_model.mean()), float(g.mae_ratio.mean()))} for c, g in p.groupby('crop')}
    by_region['farm yield'] = {'all farms': by_crop}
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    notes = [f'{len(p):,} sample farms from county records (seed 0), {int(p.n.sum()):,} farm-seasons; k chosen per farm from {K_GRID}: ' + ', '.join(f'k={k} for {int((p.k == k).sum())}' for k in K_GRID) + '.',
             'The same formulas run in the browser (agrigine/lib/farmmodel.ts, countyEvidence / fitCountyEvidence); this run is the check that the browser model is tested.']
    R.save(R.Card(
        code=CODE, working_id=WID, family='Theta · Your farm', name='Farm yield, the county as evidence', kind='stat',
        algorithm="The farm's own model (a ridge line on year, the county yield, drought weeks and rain; the ratio to the county under 5 seasons) blended with the county-ratio prior, w = n/(n+k) on the farm's model, k chosen per farm by the leave-one-season-out test from {1, 2, 4, 8, 16, 32}; fitted in the browser",
        target="The farm's yield per acre for a season, from its own records and the county's yield (forecast for 2026–2028)", grain='Farm × crop × season', horizon='Each recorded season (leave-one-out) and 2026–2028',
        features=['the farm\'s seasons (year, yield)', 'the county\'s yield for the season (the forecast for 2026–2028)', 'the county\'s weeks in D2+ and rain anomaly for the season', 'the county\'s 8-in-10 yield range, to widen the farm range'],
        method='Per farm: for each k, leave one season out, fit on the rest, predict it; the k with the lowest MAE sets w = n/(n+k). The range is the farm\'s leave-one-out RMSE × 1.28, widened by the county\'s range scaled by the farm ratio. Theta Beta exposes w as a slider; its score is reported at the tested w.',
        baseline="The farm's own average (the other seasons' mean); also the hackathon's ratio model (ratio × county yield) and the farm's own trend",
        test='Leave-one-season-out MAE per farm, averaged over the sample farms, by how many seasons the farm has; the same at fixed slider weights.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'backtest.parquet')], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
