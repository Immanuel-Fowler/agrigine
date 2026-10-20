"""Delta Gamma (D2): backtest the DSCI path (LightGBM per horizon bucket, the fade, persistence, the normal), rolling
origin 2016–2025; write the 2026–2028 weekly maps; card.

    python -m models.delta_drought.delta_gamma_drought_path.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R
from .model import BUCKETS, FEATURES, WEEK_STRIDE, DroughtPath, daily_departures, level_from_dsci, rows, week_normal, weekly, weekly_fade_curve

CODE, WID = 'Delta Gamma', 'D2'
OUT = D.OUT / 'delta_gamma'
FUTURE_WEEKS = 157   # three years of Tuesday maps
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Pulled forward from step 4 to step 4a so the weekly drought map exists past 2025 (PLAN § 5a #2). Training origins every 2nd week and horizons sampled inside each bucket (every k for 1–4, every 2nd for 5–12, every 3rd for 13–26) to keep a fold to minutes.",
]
KS = {'1–4 weeks': [1, 2, 3, 4], '5–12 weeks': [5, 7, 9, 11, 12], '13–26 weeks': [13, 16, 19, 22, 26]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    W = weekly(); weeks = W['weeks']; years = weeks.year.to_numpy(); n_c = W['dsci'].shape[1]
    region = B.place().set_index('fips').reindex(list(D.order())).region.to_numpy()
    scores, by_region, notes = {}, {}, []
    parts = {lab: [] for lab, _, _ in BUCKETS}
    for Y in D.TEST_YEARS:
        normal = week_normal(W['dsci'], W['woy'], weeks, Y - 1); dep = daily_departures(Y - 1)
        wdep = W['dsci'] - normal[W['woy']]
        r = weekly_fade_curve(wdep[years <= Y - 1])
        test_origins = np.where(years == Y)[0]
        for lab, a, b in BUCKETS:
            ks = KS[lab]
            # Training origins: every 2nd week whose target week lands before the test year.
            train_origins = np.array([w for w in range(12, len(weeks), WEEK_STRIDE) if years[min(w + b, len(weeks) - 1)] < Y and w + b < len(weeks)])
            tr = rows(W, dep, normal, train_origins, ks)
            te = rows(W, dep, normal, test_origins, list(range(a, b + 1)))
            te = te[np.isfinite(te.y.to_numpy()) & np.isfinite(te.dsci.to_numpy())]
            m = DroughtPath().fit(tr)
            te['pred'] = m.predict(te)
            te['fade'] = wdep[te.w.to_numpy(), te.county.to_numpy()] * r[np.minimum(te.k.to_numpy().astype(int), len(r) - 1)] - wdep[te.w.to_numpy(), te.county.to_numpy()]
            te['normal'] = -wdep[te.w.to_numpy(), te.county.to_numpy()] + (normal[(W['woy'][te.w.to_numpy()] + te.k.to_numpy().astype(int)) % 52, te.county.to_numpy()] - normal[W['woy'][te.w.to_numpy()], te.county.to_numpy()])
            te['year'] = Y
            parts[lab].append(te[['w', 'county', 'k', 'y', 'pred', 'fade', 'normal', 'year']])
            print(f"{lab:12s} {Y}: train {len(tr):,} rows, test {len(te):,}: MAE model {M.mae(te.pred, te.y):.1f}  fade {M.mae(te.fade, te.y):.1f}  persistence {M.mae(0 * te.y, te.y):.1f}  normal {M.mae(te.normal, te.y):.1f}  {time.time() - t0:.0f} s", flush=True)
    for lab, _, _ in BUCKETS:
        p = pd.concat(parts[lab], ignore_index=True); p['region'] = region[p.county.to_numpy()]
        s = {'n': int(len(p)), 'mae_model': M.mae(p.pred, p.y), 'mae_fade': M.mae(p.fade, p.y), 'mae_persistence': M.mae(0 * p.y, p.y), 'mae_normal': M.mae(p.normal, p.y), 'unit': 'DSCI points'}
        # The baseline is the better of persistence and the normal for the bucket (short leads: persistence; long: the normal).
        s['baseline_name'] = 'persistence' if s['mae_persistence'] <= s['mae_normal'] else 'normal'; s['mae_baseline'] = min(s['mae_persistence'], s['mae_normal'])
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['skill_fade'] = M.skill(s['mae_fade'], s['mae_baseline']); s['skill_vs_fade'] = M.skill(s['mae_model'], s['mae_fade'])
        s['variant'] = 'model' if s['skill_vs_fade'] >= M.MIN_GAIN and s['skill'] >= M.MIN_GAIN else ('fade' if s['skill_fade'] >= M.MIN_GAIN else 'baseline')
        s['decision'] = 'model' if s['variant'] == 'model' else 'baseline'
        scores[lab] = {'all counties': s}
        by_region[lab] = {'all counties': {rg: {'n': int(len(g)), 'skill': M.skill(M.mae(g.pred, g.y), min(M.mae(0 * g.y, g.y), M.mae(g.normal, g.y)))} for rg, g in p.groupby('region')}}
        print(f"{lab:12s} pooled: n={s['n']:,} model {s['mae_model']:.1f} fade {s['mae_fade']:.1f} persistence {s['mae_persistence']:.1f} normal {s['mae_normal']:.1f} → skill {s['skill']:+.0%} vs {s['baseline_name']}, fade {s['skill_fade']:+.0%}; serves {s['variant']}", flush=True)
        p.sample(min(len(p), 1_000_000), random_state=0).to_parquet(OUT / f'backtest_{lab.split()[0]}.parquet', index=False)
    # 2026–2028: from the last map, the served candidate per bucket for k = 1..26, then the fade (r is small by then) to the normal.
    normal = week_normal(W['dsci'], W['woy'], weeks, D.LAST_YEAR); dep = daily_departures(D.LAST_YEAR)
    wdep = W['dsci'] - normal[W['woy']]; r = weekly_fade_curve(wdep)
    last = len(weeks) - 1
    fweeks = pd.date_range(weeks[last] + pd.Timedelta(days=7), periods=FUTURE_WEEKS, freq='7D')
    fwoy = fweeks.isocalendar().week.to_numpy().astype(int).clip(1, 52) - 1
    path = np.empty((FUTURE_WEEKS, n_c), np.float32)
    for lab, a, b in BUCKETS:
        s = scores[lab]['all counties']
        ks = list(range(a, b + 1))
        if s['variant'] == 'model':
            train_origins = np.array([w for w in range(12, len(weeks) - b, WEEK_STRIDE)])
            m = DroughtPath().fit(rows(W, dep, normal, train_origins, KS[lab]))
            te = rows(W, dep, normal, np.array([last]), ks, with_target=False)
            te['pred'] = m.predict(te)
            for k in ks:
                q = te[te.k.eq(k)].sort_values('county'); path[k - 1] = W['dsci'][last] + q.pred.to_numpy()
        elif s['variant'] == 'fade':
            for k in ks:
                path[k - 1] = normal[fwoy[k - 1]] + wdep[last] * r[k]
        else:
            for k in ks:
                path[k - 1] = W['dsci'][last] if s['baseline_name'] == 'persistence' else normal[fwoy[k - 1]]
    for k in range(27, FUTURE_WEEKS + 1):
        path[k - 1] = normal[fwoy[k - 1]] + wdep[last] * (r[k] if k < len(r) else 0.0)
    path = np.clip(np.nan_to_num(path), 0, 500)
    table = level_from_dsci(W)
    level = table[np.clip((path // 10).astype(int), 0, 50)].astype(np.int16)
    np.save(OUT / 'future_dsci.npy', path); np.save(OUT / 'future_level.npy', level)
    (OUT / 'future_weeks.json').write_text(json.dumps([str(d.date()) for d in fweeks]))
    half = int(np.argmax(r < 0.5)) if (r < 0.5).any() else len(r); zero = int(np.argmax(r == 0)) if (r == 0).any() else len(r)
    notes.append(f'Weekly DSCI fade half-life {half} weeks, zero after {zero} weeks. {FUTURE_WEEKS} predicted maps from {fweeks[0].date()} to {fweeks[-1].date()} in future_dsci.npy and future_level.npy ([week][county]).')
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Delta · Drought and water', name='Drought intensity path', kind='ml',
        algorithm='Gradient-boosted trees (LightGBM, L2) on the change in DSCI k weeks ahead, one model per horizon bucket (1–4, 5–12, 13–26 weeks) with k as a feature; beyond 26 weeks the measured fade to the week-of-year normal',
        target='DSCI[w+k] − DSCI[w] for the county, k = 1..26 weeks; the map level from the DSCI', grain='County × map week', horizon='1–26 weeks modeled, then the fade; 2026–2028 maps in the app',
        features=FEATURES, method=f'LightGBM {dict((k, v) for k, v in __import__("models.delta_drought.delta_gamma_drought_path.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; training origins every {WEEK_STRIDE}nd week whose target lands before the test year; normals, departures and the fade from the years before the test year. Served per bucket: the model where it beats both the fade and the baseline by 5%, else the fade where it beats the baseline, else the baseline.',
        baseline='The better of persistence (no change) and the county\'s week-of-year normal for the bucket; the measured fade is the third candidate.', test='MAE in DSCI points by horizon bucket, rolling origin 2016–2025, pooled over every map week of the test year and every county.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'future_dsci.npy'), str(OUT / 'future_level.npy')], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
