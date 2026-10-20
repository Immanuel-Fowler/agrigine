"""Zeta Beta (R1): backtest the loss risk per cause group (AUC, Brier, per-acre MAE, decile lift of dollars), rolling
origin 2016–2025; forecast 2026 (and carry it to 2027–2028); card.

    python -m models.zeta_risk.zeta_beta_insurance_risk.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import data as D, metrics as M, registry as R
from .model import FEATURES, GROUPS, HIST, LossRisk, table

CODE, WID = 'Zeta Beta', 'R1'
OUT = D.OUT / 'zeta_beta'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "The plan's forward-looking inputs (Gamma Beta's temperature trend, Delta's drought outlook, Alpha Gamma's q10) are represented by the county's typical season through the origin and its yield volatility: a season ahead those forecasts are the county's climatology, which is what these columns are.",
    "Price decline is modeled like the other groups rather than separately; its card row is labeled a market effect and the app shows its expected value only as part of the total.",
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    t = table()
    region = t.region
    scores, by_region, fc, notes = {}, {}, [], []
    for grp in GROUPS:
        g = t[t.cause.eq(grp)]
        parts = []
        for Y in D.TEST_YEARS:
            tr = g[g.target_year.le(Y - 1) & g.y_amt.notna()]; te = g[g.target_year.eq(Y) & g.y_amt.notna()].copy()
            if len(tr) < 500 or len(te) < 50:
                continue
            m = LossRisk().fit(tr)
            te['p'], te['expected'] = m.predict(te)
            te['base'] = te.hist_mean          # the 10-year mean $/acre through the origin
            parts.append(te[['fips', 'crop', 'target_year', 'y_amt', 'y_usd', 'y_acres', 'p', 'expected', 'base', 'region']])
            print(f"{grp:8s} {Y}: train {len(tr):,}  test {len(te):,}  paid {float((te.y_amt > 0).mean()):.1%}  AUC {M.auc(te.p, te.y_amt > 0):.3f}  $/ac MAE {M.mae(te.expected, te.y_amt):.2f} vs mean {M.mae(te.base, te.y_amt):.2f}  {time.time() - t0:.0f} s", flush=True)
        if not parts:
            continue
        p = pd.concat(parts, ignore_index=True)
        paid = (p.y_amt > 0).astype(float)
        s = {'n': int(len(p)), 'paid_share': float(paid.mean()), 'auc': M.auc(p.p, paid), 'auc_baseline': M.auc(p.base, paid), 'brier_any': M.brier(p.p, paid), 'brier_any_baseline': M.brier(np.clip(p.base, 0, 1) * 0 + p.groupby('fips').y_amt.transform(lambda s: 0) + float(paid.mean()), paid),
             'mae_model': M.mae(p.expected, p.y_amt), 'mae_baseline': M.mae(p.base, p.y_amt), 'unit': 'USD per planted acre',
             'decile_lift_model': M.decile_lift(p.expected, p.y_usd), 'decile_lift_baseline': M.decile_lift(p.base, p.y_usd),
             'dollars_total': float(p.y_usd.sum())}
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['skill_auc'] = M.skill(1 - s['auc'], 1 - s['auc_baseline']) if np.isfinite(s['auc_baseline']) else None
        s['decision'] = M.decide(s['skill'])
        scores[grp] = {'next season': s}
        by_region[grp] = {'next season': {r: {'n': int(len(q)), 'skill': M.skill(M.mae(q.expected, q.y_amt), M.mae(q.base, q.y_amt)), 'auc': M.auc(q.p, (q.y_amt > 0).astype(float))} for r, q in p.groupby('region')}}
        print(f"{grp:8s} pooled: n={s['n']:,} paid {s['paid_share']:.0%}  AUC {s['auc']:.3f} (history {s['auc_baseline']:.3f})  $/ac MAE {s['mae_model']:.2f} vs 10-yr mean {s['mae_baseline']:.2f} (skill {s['skill']:+.0%})  top-decile dollars {s['decile_lift_model']:.0%} vs {s['decile_lift_baseline']:.0%}; serves {s['decision']}", flush=True)
        p.to_parquet(OUT / f'backtest_{grp}.parquet', index=False)
        # 2026 from the full record (origin 2025); 2027–2028 carry it (the inputs a year out are the same climatology).
        m = LossRisk().fit(g[g.y_amt.notna()])
        at = g[g.year.eq(D.LAST_YEAR)].copy()
        at['p'], at['expected'] = m.predict(at)
        for h in (1, 2, 3):
            fc.append(pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': at.crop.to_numpy(), 'cause': grp, 'year': D.LAST_YEAR + h, 'h': h, 'p_any': at.p.to_numpy(), 'expected_per_acre': at.expected.to_numpy(),
                                    'expected_usd': (at.expected * at.acres_planted).to_numpy(), 'mean_per_acre': at.hist_mean.to_numpy(), 'mean_usd': (at.hist_mean * at.acres_planted).to_numpy(), 'served': s['decision']}))
    fc = pd.concat(fc); fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    served = [g for g in GROUPS if g in scores and scores[g]['next season']['decision'] == 'model']
    notes.append(f"{len(fc):,} forecasts (county × crop × cause × year); the model serves for {', '.join(served) if served else 'no cause'}; the 10-year mean elsewhere. Price decline is a market effect, kept in the total only.")
    R.save(R.Card(
        code=CODE, working_id=WID, family='Zeta · Risk and loss', name='Insurance loss risk by cause', kind='ml',
        algorithm='Two-stage gradient-boosted trees per cause group (LightGBM): a binary classifier for any payout next season and a Gamma regressor for the dollars per planted acre where there was one; expected loss = p × amount',
        target='Next season\'s crop-insurance indemnity per planted acre, by cause group (drought, heat, wet, hail, wind, freeze, price, other), and the chance of any', grain='County × crop × cause × season', horizon='1 season (2026; carried to 2027–2028)',
        features=FEATURES, method=f'Features at the origin: the cause\'s {HIST}-year mean $/acre and share of years paid, last year\'s $/acre and policies indemnified, log planted acres, irrigated share, soil, the typical season through the origin (mean DSCI, D2+ weeks, heat days), yield volatility, crop, region. Rolling origin 2016–2025, train on answers ≤ Y−1.',
        baseline=f'The {HIST}-year mean payout per planted acre for the cause (what the app showed for 2026–2028).',
        test='Per-acre MAE of the expected payout against the actual (zeros included), AUC of the any-payout chance against the history\'s own ranking, and the share of all dollars in the top decile of predicted risk; pooled over 2016–2025.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
