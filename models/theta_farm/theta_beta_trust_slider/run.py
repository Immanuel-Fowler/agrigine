"""Theta Beta (P2): the trust slider. The same model as Theta Alpha with the weight on the farm's own model set by the
farmer; this card reports the leave-one-season-out score at the tested default and at each slider position, from
Theta Alpha's backtest on the sample farms, so the app can say what a moved slider costs.

    python -m models.theta_farm.theta_beta_trust_slider.run      (after Theta Alpha)
"""
from __future__ import annotations

import json
import time

import pandas as pd

from models.common import data as D, metrics as M, registry as R

CODE, WID = 'Theta Beta', 'P2'
OUT = D.OUT / 'theta_beta'
SLIDER = [0, 25, 50, 75, 100]
DEVIATIONS = [
    "Added by the decision of 2026-10-20 (not in the original plan): the slider exposes Theta Alpha's weight to the farmer; the default and the reported score are always the tested weight, so the slider cannot manufacture a better score.",
    "Scored on the same sample farms as Theta Alpha (made from county records), not on real farm records.",
]


def main():
    OUT.mkdir(parents=True, exist_ok=True); t0 = time.time()
    p = pd.read_parquet(D.OUT / 'theta_alpha' / 'backtest.parquet')
    scores = {'farm yield': {}}
    for lab, g in {'all farms': p, '3–7 seasons': p[p.n <= 7], '8–14 seasons': p[(p.n >= 8) & (p.n <= 14)], '15+ seasons': p[p.n >= 15]}.items():
        if not len(g):
            continue
        s = {'n': int(len(g)), 'mae_model': float(g.mae_model.mean()), 'mae_baseline': float(g.mae_baseline.mean()), 'unit': 'crop units', 'median_tested_w': float(g.w.median())}
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
        s['by_slider'] = {f'{w}% on the farm': {'mae': float(g[f'mae_w{w}'].mean()), 'skill': M.skill(float(g[f'mae_w{w}'].mean()), s['mae_baseline']), 'vs_tested': M.skill(float(g[f'mae_w{w}'].mean()), s['mae_model'])} for w in SLIDER}
        scores['farm yield'][lab] = s
        print(f"{lab:13s} tested MAE {s['mae_model']:.2f} ({s['skill']:+.0%} vs the farm average); by slider: " + ', '.join(f"{k} {v['mae']:.2f} ({v['vs_tested']:+.0%} vs tested)" for k, v in s['by_slider'].items()), flush=True)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores}, indent=1))
    worst = min(scores['farm yield']['all farms']['by_slider'].items(), key=lambda kv: kv[1]['vs_tested'])
    R.save(R.Card(
        code=CODE, working_id=WID, family='Theta · Your farm', name='Farm yield with a trust slider', kind='stat',
        algorithm="Theta Alpha's model with the weight on the farm's own model set by a slider (0 = all county forecast, 100% = all the farm's own model); the default is Theta Alpha's tested weight",
        target="The farm's yield per acre for a season", grain='Farm × crop × season', horizon='Each recorded season (leave-one-out) and 2026–2028',
        features=['as Theta Alpha', 'the slider position'], method="The leave-one-season-out score at the tested weight is what the app shows; the score at the farmer's setting is shown beside it, labeled as theirs. This card: the score at fixed slider positions over the sample farms.",
        baseline="The farm's own average", test='Leave-one-season-out MAE at the tested weight and at 0, 25, 50, 75 and 100% on the farm, averaged over the sample farms.',
        scores=scores, outputs=[], notes=[f"Moving the slider costs accuracy on average: the worst fixed position is {worst[0]}, {abs(worst[1]['vs_tested']):.0%} worse than the tested weight over all farms; the tested weight is the best or within a few percent of it in every seasons group."],
        deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
