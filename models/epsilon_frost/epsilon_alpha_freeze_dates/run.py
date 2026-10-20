"""Epsilon Alpha (F1): backtest the drifting freeze-date quantiles against the county's flat quantiles; the safe-date test;
forecasts; card.

    python -m models.epsilon_frost.epsilon_alpha_freeze_dates.run
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R, trend as T
from models.gamma_climate.gamma_gamma_rain_distribution.model import neighbors
from .model import ALPHAS, FEATURES, TARGETS, FreezeQuantiles, baseline_quantiles, rows_at, shifted_quantiles

CODE, WID = 'Epsilon Alpha', 'F1'
OUT = D.OUT / 'epsilon_alpha'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "The risk curve by date (frost_spring, frost_fall channels) is not produced and the survival challenger is not built; only q10/q50/q90 and the safe date. Step 4a adds Epsilon Beta (PLAN § 5a #1)."
]
YEARS = np.array(D.YEARS)
KS = (6, 12, 24, 48, 1e9)


def pin(q, y):
    return float(np.mean([M.pinball(q[:, i], y, a) for i, a in enumerate(ALPHAS)]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--horizons', default='1,2,3')
    a = ap.parse_args()
    horizons = [int(x) for x in a.horizons.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    S, freeze = B.place(), D.freeze()
    t0 = time.time(); scores, by_region, fc, preds_all = {}, {}, [], []
    for name, col in TARGETS.items():
        scores[name], by_region[name] = {}, {}
        wide, fips = T.wide_table(freeze, col, D.YEARS)
        place = S.set_index('fips').reindex(fips)
        reg = place.region.to_numpy()
        nb = neighbors(S, fips)
        kbest = None
        for h in horizons:
            parts = []
            for Y in D.TEST_YEARS:
                through = Y - h
                tr = pd.concat([rows_at(wide, fips, place, nb, t, h) for t in range(D.YEARS[0] + 4, through - h + 1)])
                te = rows_at(wide, fips, place, nb, through, h)
                te = te[te.y.notna() & te.h50.notna()]
                q = FreezeQuantiles().fit(tr[tr.y.notna() & tr.h50.notna()]).predict(te)
                b = baseline_quantiles(te)
                d = te[['fips', 'region', 'target_year', 'h', 'y', 'n_through']].assign(l10=q[:, 0], l50=q[:, 1], l90=q[:, 2], b10=b[:, 0], b50=b[:, 1], b90=b[:, 2])
                for k in KS:
                    sq = shifted_quantiles(wide, reg, te, through, h, k)
                    d[f's10_{k:.0f}'], d[f's50_{k:.0f}'], d[f's90_{k:.0f}'] = sq[:, 0], sq[:, 1], sq[:, 2]
                parts.append(d)
            p = pd.concat(parts, ignore_index=True)
            b = p[['b10', 'b50', 'b90']].to_numpy(); lq = p[['l10', 'l50', 'l90']].to_numpy()
            if kbest is None:  # k for the shift is chosen on horizon 1
                kbest = min(KS, key=lambda k: pin(p[[f's10_{k:.0f}', f's50_{k:.0f}', f's90_{k:.0f}']].to_numpy(), p.y))
            sq = p[[f's10_{kbest:.0f}', f's50_{kbest:.0f}', f's90_{kbest:.0f}']].to_numpy()
            # LightGBM replaces the shift only when it wins by 5%.
            variant = 'lgbm' if M.skill(pin(lq, p.y), pin(sq, p.y)) >= M.MIN_GAIN else 'shift'
            q = lq if variant == 'lgbm' else sq
            p['q10'], p['q50'], p['q90'] = q[:, 0], q[:, 1], q[:, 2]
            # The safe date: spring uses q90 (plant after it, a later freeze should happen ≤ 10% of years); fall uses q10.
            late = (p.y > p.q90) if name == 'spring' else (p.y < p.q10)
            late_b = (p.y > p.b90) if name == 'spring' else (p.y < p.b10)
            s = {'n': len(p), 'pinball_model': pin(q, p.y), 'pinball_baseline': pin(b, p.y), 'mae_median_model': M.mae(q[:, 1], p.y), 'mae_median_baseline': M.mae(b[:, 1], p.y),
                 'bias_median_model': M.bias(q[:, 1], p.y), 'bias_median_baseline': M.bias(b[:, 1], p.y),
                 'coverage': M.coverage(q[:, 0], q[:, 2], p.y), 'coverage_baseline': M.coverage(b[:, 0], b[:, 2], p.y),
                 'safe_date_miss_share': float(late.mean()), 'safe_date_miss_share_baseline': float(late_b.mean()), 'unit': 'days',
                 'variant': variant, 'k': kbest, 'pinball_lgbm': pin(lq, p.y), 'pinball_shift': pin(sq, p.y), 'coverage_lgbm': M.coverage(lq[:, 0], lq[:, 2], p.y),
                 'pinball_shift_by_k': {f'{k:.0f}': pin(p[[f's10_{k:.0f}', f's50_{k:.0f}', f's90_{k:.0f}']].to_numpy(), p.y) for k in KS}}
            s['skill'] = M.skill(s['pinball_model'], s['pinball_baseline']); s['decision'] = M.decide(s['skill'])
            scores[name][str(h)] = s
            by_region[name][str(h)] = {r: {'n': len(g), 'skill': M.skill(pin(g[['q10', 'q50', 'q90']].to_numpy(), g.y), pin(g[['b10', 'b50', 'b90']].to_numpy(), g.y)), 'coverage': M.coverage(g.q10, g.q90, g.y),
                                           'bias_median_baseline': M.bias(g.b50, g.y)} for r, g in p.groupby('region')}
            preds_all.append(p.assign(target=name))
            print(f"{name:6s} h={h}  n={s['n']:,}  pinball {s['pinball_model']:.2f} vs flat {s['pinball_baseline']:.2f}  skill {s['skill']:+.0%}  median MAE {s['mae_median_model']:.1f} vs {s['mae_median_baseline']:.1f} d  bias {s['bias_median_model']:+.1f} vs {s['bias_median_baseline']:+.1f} d  coverage {s['coverage']:.2f}/{s['coverage_baseline']:.2f}  safe-date miss {s['safe_date_miss_share']:.1%} vs {s['safe_date_miss_share_baseline']:.1%}  [{variant}, k={kbest:.0f}; lgbm {s['pinball_lgbm']:.2f} cov {s['coverage_lgbm']:.2f}, shift {s['pinball_shift']:.2f}]", flush=True)
            # Forecast from the full record.
            tr = pd.concat([rows_at(wide, fips, place, nb, t, h) for t in range(D.YEARS[0] + 4, D.LAST_YEAR - h + 1)])
            at = rows_at(wide, fips, place, nb, D.LAST_YEAR, h); ok = at.h50.notna()
            qf = FreezeQuantiles().fit(tr[tr.y.notna() & tr.h50.notna()]).predict(at[ok]) if variant == 'lgbm' else shifted_quantiles(wide, reg, at[ok], D.LAST_YEAR, h, kbest)
            bf = baseline_quantiles(at[ok])
            fc.append(pd.DataFrame({'fips': at.fips[ok].to_numpy(), 'target': name, 'year': D.LAST_YEAR + h, 'h': h, 'model_q10': qf[:, 0], 'model_q50': qf[:, 1], 'model_q90': qf[:, 2],
                                    'county_q10': bf[:, 0], 'county_q50': bf[:, 1], 'county_q90': bf[:, 2], 'served': s['decision']}))
    pd.concat(preds_all).to_parquet(OUT / 'backtest.parquet', index=False)
    fc = pd.concat(fc)
    # Safe planting date = the served spring q90; frost-free days = served fall q10 − served spring q90.
    sp = fc[fc.target.eq('spring')].set_index(['fips', 'year']); fa = fc[fc.target.eq('fall')].set_index(['fips', 'year'])
    served = lambda d, c: np.where(d.served.eq('model'), d[f'model_{c}'], d[f'county_{c}'])
    both = sp.join(fa, lsuffix='_sp', rsuffix='_fa', how='inner')
    both['safe_planting_doy'] = np.where(both.served_sp.eq('model'), both.model_q90_sp, both.county_q90_sp)
    both['first_fall_q10_doy'] = np.where(both.served_fa.eq('model'), both.model_q10_fa, both.county_q10_fa)
    both['frost_free_days'] = both.first_fall_q10_doy - both.safe_planting_doy
    both.reset_index()[['fips', 'year', 'safe_planting_doy', 'first_fall_q10_doy', 'frost_free_days']].to_parquet(OUT / 'planting.parquet', index=False)
    fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Epsilon · Frost and planting', name='Freeze dates and safe planting', kind='ml',
        algorithm='The county\'s flat freeze-date quantiles shifted by a shrunk linear trend in the date (slope toward the climate region\'s, w = n/(n+k)); a quantile LightGBM (α = 0.1, 0.5, 0.9, year as an input, conformally widened) replaces it only where it wins by 5%',
        target='q10/q50/q90 of last_spring_freeze_doy and first_fall_freeze_doy at T+h, h = 1, 2, 3; safe planting date = spring q90; frost-free days = fall q10 − spring q90', grain='County × year', horizon='1, 2, 3 years',
        features=FEATURES, method=f'LightGBM {dict((k, v) for k, v in __import__("models.epsilon_frost.epsilon_alpha_freeze_dates.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; history quantiles are of the county\'s record through the origin, counties with under 8 seasons pool their 4 nearest neighbors; its band is widened by the 80% quantile of max(q10 − y, y − q90) on the latest answer year in training. The shift variant\'s k is chosen on horizon 1 from {KS}. Chosen per target and horizon: see variant in scores. The survival-model challenger (discrete-time hazard by day of year) is not built yet.',
        baseline='The county\'s flat empirical q10/q50/q90 through the origin.', test='Mean pinball loss over the three quantiles, rolling origin 2016–2025; median MAE and bias in days; coverage of q10–q90 (target 0.80); the safe-date miss share (spring: actual later than q90; fall: earlier than q10; target ≤ 10%).',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet'), str(OUT / 'planting.parquet')], notes=[f'{len(fc):,} freeze-date distributions and {len(both):,} planting rows for 2026–2028.'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
