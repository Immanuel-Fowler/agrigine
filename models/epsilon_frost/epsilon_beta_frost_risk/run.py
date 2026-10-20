"""Epsilon Beta (F2): backtest the frost-risk curves (empirical, neighbor-pooled, parametric) on every day of 2016–2025,
the safe-date test, the implied quantiles; write the static risk channels and the safe dates; card.

    python -m models.epsilon_frost.epsilon_beta_frost_risk.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R
from .model import DAYS, K_NEIGHBORS, K_SHRINK, SAFE, TARGETS, curves, quantile_from_curve, safe_date, table, truth

CODE, WID = 'Epsilon Beta', 'F2'
OUT = D.OUT / 'epsilon_beta'
CANDIDATES = ['empirical', 'pooled', 'normal']
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Built as the parametric and pooled curves against the empirical one rather than a fitted discrete-time hazard (PLAN § 5a #1 named lifelines/logistic hazard): with 26 seasons per county, the normal survival function with neighbor-shrunk mean and sd is the smooth hazard; a learned hazard is the next challenger if this one leaves skill on the table.",
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); scores, by_region, notes = {}, {}, []
    static = {}
    for target in TARGETS:
        arr, fips, nb, S = table(target); region = S.region.to_numpy(); days = DAYS[target]
        scores[target], by_region[target] = {}, {}
        acc = {c: [] for c in CANDIDATES}; tr_all = []; miss = {c: [] for c in CANDIDATES}; pin = {c: [] for c in CANDIDATES}
        for Y in D.TEST_YEARS:
            cv = curves(arr, nb, Y - 1, target); tr = truth(arr, Y, target)
            tr_all.append(tr)
            actual = arr[:, np.where(np.array(D.YEARS) == Y)[0][0]]
            for c in CANDIDATES:
                acc[c].append(cv[c])
                sd = safe_date(cv[c], target)
                # Spring: a freeze after the safe date; fall: a freeze before the frost-free end.
                m = (actual > sd) if target == 'spring' else (actual < sd)
                miss[c].append(np.where(np.isfinite(actual), m, np.nan))
                # The implied quantiles of the freeze date against the actual date, pinball at 0.1/0.5/0.9.
                qs = {0.1: quantile_from_curve(cv[c], target, 0.9 if target == 'spring' else 0.1), 0.5: quantile_from_curve(cv[c], target, 0.5), 0.9: quantile_from_curve(cv[c], target, 0.1 if target == 'spring' else 0.9)}
                ok = np.isfinite(actual)
                pin[c].append(np.mean([M.pinball(qs[a][ok], actual[ok], a) for a in (0.1, 0.5, 0.9)]))
        T = np.concatenate(tr_all, 0)
        for c in CANDIDATES:
            P = np.concatenate(acc[c], 0)
            s = {'n': int(T.size), 'brier': M.brier(P.reshape(-1), T.reshape(-1)), 'safe_date_miss_share': float(np.nanmean(np.concatenate(miss[c]))), 'pinball_quantiles': float(np.mean(pin[c]))}
            scores[target][c] = s
        base = scores[target]['empirical']
        for c in CANDIDATES:
            s = scores[target][c]; s['brier_model'] = s['brier']; s['brier_baseline'] = base['brier']; s['skill'] = M.skill(s['brier'], base['brier']); s['unit'] = 'Brier of the daily risk'
            s['decision'] = M.decide(s['skill']) if c != 'empirical' else 'baseline'
            print(f"{target:6s} {c:9s}  Brier {s['brier']:.4f} (skill {s['skill']:+.1%})  safe-date miss {s['safe_date_miss_share']:.1%}  pinball on q10/50/90 {s['pinball_quantiles']:.2f} d", flush=True)
        served = max(['pooled', 'normal'], key=lambda c: scores[target][c]['skill'])
        served = served if scores[target][served]['decision'] == 'model' else 'empirical'
        scores[target]['served'] = {'n': base['n'], 'candidate': served, 'brier_model': scores[target][served]['brier'], 'brier_baseline': base['brier'], 'skill': scores[target][served]['skill'], 'decision': scores[target][served]['decision'] if served != 'empirical' else 'baseline', 'safe_date_miss_share': scores[target][served]['safe_date_miss_share'], 'unit': 'Brier of the daily risk'}
        P = np.concatenate(acc[served], 0); reg = np.tile(region, len(D.TEST_YEARS))
        by_region[target]['served'] = {rg: {'n': int((reg == rg).sum() * len(days)), 'skill': M.skill(M.brier(P[reg == rg].reshape(-1), T[reg == rg].reshape(-1)), M.brier(np.concatenate(acc['empirical'], 0)[reg == rg].reshape(-1), T[reg == rg].reshape(-1)))} for rg in np.unique(reg)}
        # The static channels from the full record: [county × 366 slots] risk in %, and the safe dates.
        cv = curves(arr, nb, D.LAST_YEAR, target)[served]
        full = np.full((len(fips), 366), np.nan, np.float32)
        full[:, days - 1] = cv * 100
        if target == 'spring':
            full[:, :days[0] - 1] = full[:, [days[0] - 1]]; full[:, days[-1]:] = 0.0
        else:
            full[:, :days[0] - 1] = 0.0; full[:, days[-1]:] = full[:, [days[-1] - 1]]
        static[target] = {'fips': fips, 'risk': full, 'safe': safe_date(cv, target), 'q50': quantile_from_curve(cv, target, 0.5)}
        notes.append(f"{target}: serves the {served} curve; safe-date miss {scores[target]['served']['safe_date_miss_share']:.1%} (target ≤ {SAFE:.0%}).")
    pd.DataFrame({'fips': static['spring']['fips'], 'safe_planting_doy': static['spring']['safe'], 'spring_q50': static['spring']['q50']}) \
        .merge(pd.DataFrame({'fips': static['fall']['fips'], 'frost_free_end_doy': static['fall']['safe'], 'fall_q50': static['fall']['q50']}), on='fips', how='outer') \
        .assign(frost_free_days=lambda d: d.frost_free_end_doy - d.safe_planting_doy).to_parquet(OUT / 'planting.parquet', index=False)
    for target in TARGETS:
        np.save(OUT / f'risk_{target}.npy', static[target]['risk']); pd.Series(static[target]['fips']).to_frame('fips').to_parquet(OUT / f'risk_{target}_fips.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Epsilon · Frost and planting', name='Frost risk by date', kind='stat',
        algorithm=f'The frost-risk curve per county and calendar day: the empirical share of years (baseline), the same share pooled with the {K_NEIGHBORS} nearest counties, or a normal survival function with the county\'s freeze-date mean and sd shrunk toward its neighbors\' (w = n/(n+{K_SHRINK:.0f})); the best curve by Brier serves',
        target='Spring: P(another freeze on or after day d); fall: P(a freeze has come by day d). Safe planting date = first spring day at ≤ 10%; frost-free end = last fall day at ≤ 10%; the freeze-date quantiles are the curve\'s crossings',
        grain='County × calendar day', horizon='Any date (a static channel; it does not drift with the year)',
        features=['the county\'s freeze dates through the origin', f'its {K_NEIGHBORS} nearest counties\''], method='Curves from the years ≤ the origin, scored on every day of each test year 2016–2025 (spring: days 1–220; fall: 200–366), pooled over counties; the served curve is the candidate with the best Brier if it beats the empirical curve by 5%.',
        baseline='The empirical curve: the share of past years with a freeze on or after (spring) / by (fall) the date.',
        test='Brier of the daily risk against what happened; the safe-date miss share (a freeze after the spring safe date, before the fall frost-free end; target ≤ 10%); mean pinball of the implied q10/q50/q90 freeze dates.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'risk_spring.npy'), str(OUT / 'risk_fall.npy'), str(OUT / 'planting.parquet')], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
