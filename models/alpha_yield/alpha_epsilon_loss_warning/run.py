"""Alpha Epsilon (Y4): backtest the crop-loss warning per crop (Brier, AUC, reliability by quarter of the season and on the
inspection date, the watch list against the drought list), leave-one-year-out daily channels, card.

    python -m models.alpha_yield.alpha_epsilon_loss_warning.run [--crops corn,soybeans] [--no-loyo]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.alpha_yield.alpha_delta_yield_nowcast.model import FEATURES, INSPECTION, SeasonRows
from models.alpha_yield.alpha_delta_yield_nowcast.run import BANDS, inspection_list
from models.common import data as D, metrics as M, registry as R
from .model import LossWarning, attach_signals

CODE, WID = 'Alpha Epsilon', 'Y4'
OUT = D.OUT / 'alpha_epsilon'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Serving rule tightened beyond the plan: the model serves only where it beats both the D2+ list and the training loss rate by 5% on Brier and its watch list holds more losses than the drought list (the D2+ list is a 0/1 guess, so beating it alone is cheap).",
    "Inputs added beyond the plan (PLAN § 5a): the drought map in effect (D2+ flag), Delta Beta's 4- and 8-week drought chance and Alpha Delta's nowcast for the same day, from the leave-one-year-out files."
]


def score(q: pd.DataFrame) -> dict:
    s = {'n': int(len(q)), 'positive_rate': float(q.loss.mean()), 'brier_model': M.brier(q.pred, q.loss), 'brier_raw': M.brier(q.raw, q.loss),
         'brier_baseline': M.brier(q.d2_now.fillna(0), q.loss), 'brier_loss_rate': M.brier(q.rate, q.loss), 'auc': M.auc(q.pred, q.loss), 'auc_drought': M.auc(q.d2_now.fillna(0), q.loss), 'unit': 'Brier'}
    s['skill'] = M.skill(s['brier_model'], s['brier_baseline']); s['skill_vs_loss_rate'] = M.skill(s['brier_model'], s['brier_loss_rate'])
    # The D2+ list is a 0/1 guess, so beating it on Brier is cheap: the model serves only where it also beats the loss rate by 5%.
    s['decision'] = M.decide(min(s['skill'], s['skill_vs_loss_rate']))
    bins = np.clip((q.pred.to_numpy() * 10).astype(int), 0, 9)
    s['reliability'] = [{'bin': b, 'n': int((bins == b).sum()), 'mean_pred': float(q.pred[bins == b].mean()) if (bins == b).any() else None, 'observed': float(q.loss[bins == b].mean()) if (bins == b).any() else None} for b in range(10)]
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--no-loyo', action='store_true')
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); scores, by_region, notes = {}, {}, []
    from models.common import blocks as B
    region = B.place().set_index('fips').reindex(list(D.order())).region.to_numpy()
    for crop in a.crops.split(','):
        sr = SeasonRows(crop); n_c = sr.cube.shape[3]
        daily = np.full((len(D.DATES), n_c), np.nan, np.float16)
        parts, insp = [], []
        years = list(D.TEST_YEARS) + ([] if a.no_loyo else [y for y in D.YEARS if y not in D.TEST_YEARS])
        for Y in years:
            si = Y - D.YEARS[0]; C = Y + 1 if Y == D.YEARS[0] else Y - 1; ci_ = C - D.YEARS[0]
            train_seasons = [s for s in range(len(D.YEARS)) if (D.YEARS[s] < C if Y in D.TEST_YEARS else s not in (si, ci_))]
            tr = attach_signals(sr.rows(train_seasons, sr.train_days()), sr)
            if len(tr) < 1000 or not sr.has_target[si].any() or tr.loss.nunique() < 2:
                continue
            cal = attach_signals(sr.rows([ci_], sr.train_days()), sr)
            m = LossWarning().fit(tr, cal)
            n_days = sr.season_length(si)
            te = attach_signals(sr.rows([si], np.arange(n_days), with_target_only=False), sr)
            te['raw'] = m.predict_raw(te); te['pred'] = m.predict(te); te['rate'] = float(tr.loss.mean())
            a_day, b_day = D.season_days(crop, Y)
            grid = np.full((n_days, n_c), np.nan, np.float32); grid[te.dos.to_numpy(), te.county.to_numpy()] = te.pred.to_numpy()
            with_target = np.isfinite(sr.expected[si]); grid[:, ~with_target] = np.nan
            yr_start = max(0, D.day_index(pd.Timestamp(Y - 1 if crop == 'wheat' else Y, 9 if crop == 'wheat' else 1, 1))); yr_end = min(D.day_index(pd.Timestamp(Y, 12, 31)), len(D.DATES) - 1)
            daily[yr_start:max(a_day, 0), with_target] = float(tr.loss.mean()); daily[max(a_day, 0):b_day + 1] = grid[max(0, -a_day):]; daily[b_day + 1:yr_end + 1] = grid[-1]
            if Y in D.TEST_YEARS:
                sc = te[np.isfinite(te.loss.to_numpy())]
                parts.append(sc[['season', 'dos', 'county', 'frac', 'loss', 'y', 'raw', 'pred', 'rate', 'd2_now']].assign(year=Y))
                dos = sr.day_of_season(si, *INSPECTION[crop])
                if dos is not None:
                    insp.append(sc[sc.dos.eq(dos)].assign(year=Y))
            end = te[np.isfinite(te.loss.to_numpy()) & te.dos.eq(n_days - 1)]
            print(f"{crop:9s} {Y}: train {len(tr):,} rows (loss rate {tr.loss.mean():.1%}), end-of-season Brier {M.brier(end.pred, end.loss):.4f} vs D2+ list {M.brier(end.d2_now.fillna(0), end.loss):.4f}, AUC {M.auc(end.pred, end.loss):.3f}  {time.time() - t0:.0f} s", flush=True)
        if not parts:
            continue
        p = pd.concat(parts, ignore_index=True); p['region'] = region[p.county.to_numpy()]
        scores[crop], by_region[crop] = {}, {}
        for label, lo, hi in BANDS + [('end of season', 0.999, 1.01)]:
            q = p[(p.frac > lo) & (p.frac <= hi)] if label != 'end of season' else p[p.dos.eq(p.groupby('year').dos.transform('max'))]
            if len(q) and q.loss.nunique() > 1:
                scores[crop][label] = score(q)
                by_region[crop][label] = {r: {'n': int(len(g)), 'skill': M.skill(M.brier(g.pred, g.loss), M.brier(g.d2_now.fillna(0), g.loss)), 'auc': M.auc(g.pred, g.loss)} for r, g in q.groupby('region')}
        if insp:
            ins = pd.concat(insp, ignore_index=True); md = INSPECTION[crop]
            s = score(ins)
            il = inspection_list(ins, score='pred', lowest=False, flag='loss'); n_list = il.get('list_length', 0)
            s.update({k: v for k, v in il.items() if k != 'n'})
            if s['catch_drought'] is not None and s['catch_model'] <= s['catch_drought']:
                s['decision'] = 'baseline'      # the watch list must hold more losses than the drought list
            scores[crop][f'{md[0]}/{md[1]} watch list'] = s
            notes.append(f"{crop}: on {md[0]}/{md[1]} the warning's watch list (year by year, {n_list:,} counties over the ten years, the D2+ list's length) is {s.get('catch_model', float('nan')):.0%} losses vs the drought list's {(s.get('catch_drought') or float('nan')):.0%} (model ≥ drought in {s.get('years_model_at_least_drought', '?')} years); AUC {s['auc']:.2f} vs {s['auc_drought']:.2f}.")
        e = scores[crop].get('end of season', {})
        print(f"{crop:9s} pooled: end Brier {e.get('brier_model', float('nan')):.4f} vs D2+ {e.get('brier_baseline', float('nan')):.4f} (skill {e.get('skill', float('nan')):+.0%}, vs loss rate {e.get('skill_vs_loss_rate', float('nan')):+.0%}) AUC {e.get('auc', float('nan')):.3f}; "
              + '; '.join(f"{k} {v['skill']:+.0%}/{v['auc']:.2f}" for k, v in scores[crop].items() if k != 'end of season'), flush=True)
        p.sample(min(len(p), 1_500_000), random_state=0).to_parquet(OUT / f'backtest_{crop}.parquet', index=False)
        np.save(OUT / f'daily_loss_{crop}.npy', daily)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Alpha · Crop yield', name='Crop-loss warning', kind='ml',
        algorithm='Gradient-boosted tree classifier (LightGBM binary, scale_pos_weight for the loss rate, monotone constraints) with isotonic calibration on the year before the test year, one model per crop',
        target='1 if the final yield ends ≤ 90% of the trailing trend, on day d of the season', grain='County × crop × day of season', horizon='Every day of the season',
        features=FEATURES, method=f'LightGBM {dict((k, v) for k, v in __import__("models.alpha_yield.alpha_epsilon_loss_warning.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; the season cube plus the D2+ flag, Delta Beta\'s 4- and 8-week drought chance and Alpha Delta\'s nowcast for the day (leave-one-year-out files); the same rows as Alpha Delta (every 7th day of every training season); calibration on the season before the test season, never trained on; 2000–2015 by leave-one-year-out.',
        baseline='The D2+ list on the same day (1 if the county is in severe drought, else 0); also the training seasons\' loss rate.',
        test='Brier (skill vs the D2+ list), AUC and a 10-bin reliability table by quarter of the season and at season end, rolling origin 2016–2025; the inspection-date watch list, made year by year (highest predicted chance, as many counties as that year\'s D2+ list), judged by the losses it holds.',
        scores=scores, by_region=by_region, outputs=[str(OUT / f'daily_loss_{c}.npy') for c in scores], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
