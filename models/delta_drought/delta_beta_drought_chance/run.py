"""Delta Beta (D1): rolling-origin backtest 2016–2025 of the 4- and 8-week severe-drought chance with calibration,
leave-one-year-out predictions for 2000–2015, the fade for 2026–2028, daily output arrays, card.

    python -m models.delta_drought.delta_beta_drought_chance.run [--horizons 4w,8w] [--no-loyo]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R
from .model import FEATURES, HORIZONS, YEARS_OF_DAY, MONTH_OF_DAY, DroughtChance, rows, statics, train_days, usual_rate

CODE, WID = 'Delta Beta', 'D1'
OUT = D.OUT / 'delta_beta'
FUTURE_DATES = pd.date_range(f'{D.LAST_YEAR + 1}-01-01', f'{D.LAST_YEAR + 3}-12-31')


def year_days(y: int) -> np.ndarray:
    return np.where(YEARS_OF_DAY == y)[0]


def score(p: pd.DataFrame) -> dict:
    s = {'n': int(p.y.notna().sum()), 'positive_rate': float(np.nanmean(p.y)), 'brier_model': M.brier(p.pred, p.y), 'brier_raw': M.brier(p.raw, p.y),
         'brier_baseline': M.brier(p.usual, p.y), 'brier_same_as_now': M.brier(p.same, p.y), 'auc': M.auc(p.pred, p.y), 'auc_usual': M.auc(p.usual, p.y), 'unit': 'Brier'}
    s['skill'] = M.skill(s['brier_model'], s['brier_baseline']); s['skill_vs_same_as_now'] = M.skill(s['brier_model'], s['brier_same_as_now'])
    s['decision'] = M.decide(s['skill'])
    bins = np.clip((p.pred.to_numpy() * 10).astype(int), 0, 9)
    s['reliability'] = [{'bin': b, 'n': int((bins == b).sum()), 'mean_pred': float(p.pred[bins == b].mean()) if (bins == b).any() else None, 'observed': float(p.y[bins == b].mean()) if (bins == b).any() else None} for b in range(10)]
    return s


def fade_curve(dep: np.ndarray, max_lag: int = 400, step_counties: int = 3) -> np.ndarray:
    """Lag autocorrelation of the departures (pred − usual), pooled over counties (every `step_counties`-th), monotone, 0 once under 0.05."""
    d = dep[:, ::step_counties].astype(np.float32)
    r = np.ones(max_lag + 1, np.float32)
    for L in range(1, max_lag + 1):
        a, b = d[:-L].reshape(-1), d[L:].reshape(-1); ok = np.isfinite(a) & np.isfinite(b)
        r[L] = np.corrcoef(a[ok], b[ok])[0, 1] if ok.sum() > 1000 else 0.0
    r = np.minimum.accumulate(np.nan_to_num(r)); r[r < 0.05] = 0
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--horizons', default=','.join(HORIZONS))
    ap.add_argument('--no-loyo', action='store_true', help='skip the 2000–2015 leave-one-year-out predictions')
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cube = B.drought_cube(); S = statics(); n_c = cube.shape[2]
    region = B.place().set_index('fips').reindex(list(D.order())).region.to_numpy()
    scores, by_region, notes = {'all days': {}, 'onsets': {}}, {'all days': {}, 'onsets': {}}, []
    for name in a.horizons.split(','):
        h = HORIZONS[name]; label = B.drought_labels(h)
        daily = np.full((len(D.DATES), n_c), np.nan, np.float16)
        parts = []
        years = list(D.TEST_YEARS) + ([] if a.no_loyo else [y for y in D.YEARS if y not in D.TEST_YEARS])
        for Y in years:
            C = Y + 1 if Y == D.YEARS[0] else Y - 1          # the calibration year, never trained on
            excl = {Y, C} if Y not in D.TEST_YEARS else set(range(C, D.LAST_YEAR + 1))   # backtest folds: nothing from C on
            tr = rows(train_days(excl, h), cube, label, S)
            cal = rows(year_days(C)[::3], cube, label, S)
            te = rows(year_days(Y), cube, label, S)
            m = DroughtChance().fit(tr, cal)
            te['raw'] = m.predict_raw(te); te['pred'] = m.predict(te)
            train_years = np.isin(YEARS_OF_DAY, sorted({YEARS_OF_DAY[d] for d in tr.day.unique()}))
            ur = usual_rate(label, train_years)
            te['usual'] = ur[MONTH_OF_DAY[te.day.to_numpy()], te.county.to_numpy()]
            te['same'] = te.d2_now.fillna(0)
            daily[year_days(Y)] = te.pred.to_numpy(np.float16).reshape(len(year_days(Y)), n_c)
            if Y in D.TEST_YEARS:
                parts.append(te[['day', 'county', 'y', 'raw', 'pred', 'usual', 'same', 'd2_now']].assign(year=Y))
            print(f"{name} {Y}: train {len(tr):,} rows ({len(tr.day.unique())} days), Brier {M.brier(te.pred, te.y):.4f} vs usual {M.brier(te.usual, te.y):.4f} (raw {M.brier(te.raw, te.y):.4f}, AUC {M.auc(te.pred, te.y):.3f})  {time.time() - t0:.0f} s", flush=True)
        p = pd.concat(parts, ignore_index=True)
        p['region'] = region[p.county.to_numpy()]
        scores['all days'][name] = score(p); on = p[p.d2_now.eq(0)]; scores['onsets'][name] = score(on)
        by_region['all days'][name] = {r: {'n': int(g.y.notna().sum()), 'skill': M.skill(M.brier(g.pred, g.y), M.brier(g.usual, g.y)), 'auc': M.auc(g.pred, g.y)} for r, g in p.groupby('region')}
        by_region['onsets'][name] = {r: {'n': int(g.y.notna().sum()), 'skill': M.skill(M.brier(g.pred, g.y), M.brier(g.usual, g.y)), 'auc': M.auc(g.pred, g.y)} for r, g in on.groupby('region')}
        s = scores['all days'][name]; so = scores['onsets'][name]
        print(f"{name} pooled: n={s['n']:,} positive {s['positive_rate']:.1%}  Brier {s['brier_model']:.4f} vs usual {s['brier_baseline']:.4f} (skill {s['skill']:+.0%}; vs same-as-now {s['skill_vs_same_as_now']:+.0%})  AUC {s['auc']:.3f}  onsets: skill {so['skill']:+.0%} AUC {so['auc']:.3f}", flush=True)
        p.sample(min(len(p), 2_000_000), random_state=0).to_parquet(OUT / f'backtest_{name}.parquet', index=False)
        # 2026–2028: the last prediction's departure from the usual rate fades at the measured rate.
        ur_all = usual_rate(label, np.ones(len(D.DATES), bool))
        dep = daily.astype(np.float32) - ur_all[MONTH_OF_DAY]
        r = fade_curve(dep)
        last = dep[-1]
        lags = np.arange(1, len(FUTURE_DATES) + 1); rf = np.where(lags <= len(r) - 1, r[np.minimum(lags, len(r) - 1)], 0.0)
        future = np.clip(ur_all[FUTURE_DATES.month.to_numpy()] + last[None, :] * rf[:, None], 0, 1).astype(np.float16)
        np.save(OUT / f'daily_{name}.npy', daily); np.save(OUT / f'future_{name}.npy', future)
        notes.append(f'{name}: fade half-life {int(np.argmax(r < 0.5))} days, zero after {int(np.argmax(r == 0)) if (r == 0).any() else len(r)} days; daily_{name}.npy (2000–2025, each year by a model that never saw it) and future_{name}.npy (2026–2028).')
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Delta · Drought and water', name='Severe drought in 4 and 8 weeks', kind='ml',
        algorithm='Gradient-boosted tree classifier (LightGBM binary) with isotonic calibration on the year before the test year',
        target='1 if any Drought Monitor map in the next 28 (56) days shows D2+ on > 1% of the county', grain='County × day', horizon='4 and 8 weeks, every day',
        features=FEATURES, method=f'LightGBM {dict((k, v) for k, v in __import__("models.delta_drought.delta_beta_drought_chance.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; training rows every 7th day from 2000-01-18 whose label window closes before the calibration year; calibration: isotonic regression on every 3rd day of the year before the test year; 2000–2015 by leave-one-year-out (the year and its calibration year held out).',
        baseline="The county's usual rate for the calendar month over the training years; also 'same as now' (1 if in D2+ today).",
        test='Brier score pooled over 2016–2025 (skill vs the usual rate), AUC, a 10-bin reliability table; on all days and on onsets (days not in D2+).',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'daily_4w.npy'), str(OUT / 'daily_8w.npy'), str(OUT / 'future_4w.npy'), str(OUT / 'future_8w.npy')], notes=notes, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
