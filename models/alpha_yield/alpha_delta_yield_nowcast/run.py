"""Alpha Delta (Y3): backtest the in-season nowcast per crop (rolling origin 2016–2025, scored by day of season and on
the inspection date), leave-one-year-out predictions for the app's daily channels, card.

    python -m models.alpha_yield.alpha_delta_yield_nowcast.run [--crops corn,soybeans] [--no-loyo]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from models.common import data as D, metrics as M, registry as R
from .model import FEATURES, INSPECTION, LOSS_PCT, SeasonRows, YieldNowcast

CODE, WID = 'Alpha Delta', 'Y3'
OUT = D.OUT / 'alpha_delta'
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Loss: the plan's L1 objective cannot take monotone constraints in LightGBM; Huber with δ = 10 points is used instead (robust like L1).",
    "Centering: the plan fits on the anomaly minus the training mean so an ordinary season predicts the trend; tested, it shifted every prediction 6–16 points low nationally (training seasons run above their trailing trends), so the model fits the raw anomaly. Corn −3% → +1%, wheat 0% → +6%, sorghum +2% → +6%."
]
BANDS = [('first quarter', 0.0, 0.25), ('second quarter', 0.25, 0.5), ('third quarter', 0.5, 0.75), ('last quarter', 0.75, 1.01)]


def inspection_list(p: pd.DataFrame, score: str = 'pred', lowest: bool = True, flag: str | None = None) -> dict:
    """On the inspection date, year by year: the model's watch list (the n counties with the lowest predicted anomaly, or
    the highest chance, where n is that year's D2+ count) against the drought list (the counties in D2+ that day), judged
    by the losses (final anomaly ≤ −10%) each holds, summed over the years. Lists are made per year so a bad year's
    counties do not crowd out the other years' lists."""
    is_loss = (p[flag] > 0) if flag else (p.y <= LOSS_PCT)
    out = {'n': int(len(p)), 'losses': int(is_loss.sum())}
    if not len(p) or out['losses'] == 0:
        return out
    n_list = caught_m = caught_d = 0; years_won = 0; years = 0
    for _, g in p.groupby('year'):
        gl = (g[flag] > 0) if flag else (g.y <= LOSS_PCT)
        drought = gl[g.d2_now.fillna(0) > 0]; n = max(int(len(drought)), 1)
        top = (g.nsmallest(n, score) if lowest else g.nlargest(n, score)); tl = (top[flag] > 0) if flag else (top.y <= LOSS_PCT)
        n_list += n; caught_m += int(tl.sum()); caught_d += int(drought.sum()); years += 1; years_won += int(tl.mean() >= (drought.mean() if len(drought) else 0))
    out.update(list_length=n_list, catch_model=caught_m / n_list, catch_drought=caught_d / n_list, losses_caught_model=caught_m, losses_caught_drought=caught_d, years_model_at_least_drought=f'{years_won}/{years}')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--crops', default=','.join(D.CROPS))
    ap.add_argument('--no-loyo', action='store_true')
    ap.add_argument('--center', action='store_true', help='fit on the anomaly minus the training mean (the hackathon design); off by default, it biased every prediction low nationally')
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); scores, by_region, notes = {}, {}, []
    region = None
    for crop in a.crops.split(','):
        sr = SeasonRows(crop)
        if region is None:
            from models.common import blocks as B
            region = B.place().set_index('fips').reindex(list(D.order())).region.to_numpy()
        n_c = sr.cube.shape[3]
        daily = np.full((len(D.DATES), n_c), np.nan, np.float16)
        parts, insp = [], []
        years = list(D.TEST_YEARS) + ([] if a.no_loyo else [y for y in D.YEARS if y not in D.TEST_YEARS])
        for Y in years:
            si = Y - D.YEARS[0]
            train_seasons = [s for s in range(len(D.YEARS)) if (D.YEARS[s] < Y if Y in D.TEST_YEARS else s != si)]
            tr = sr.rows(train_seasons, sr.train_days())
            if len(tr) < 1000 or not sr.has_target[si].any():
                continue
            m = YieldNowcast(centering=a.center).fit(tr)
            n_days = sr.season_length(si)
            te = sr.rows([si], np.arange(n_days), with_target_only=False)
            te['pred'] = m.predict(te)
            # The app channel: every day of the season; before it the trend (0), after it the final nowcast.
            a_day, b_day = D.season_days(crop, Y)
            grid = np.full((n_days, n_c), np.nan, np.float32); grid[te.dos.to_numpy(), te.county.to_numpy()] = te.pred.to_numpy()
            with_target = np.isfinite(sr.expected[si])
            grid[:, ~with_target] = np.nan
            yr_start = max(0, D.day_index(pd.Timestamp(Y - 1 if crop == 'wheat' else Y, 9 if crop == 'wheat' else 1, 1)))
            yr_end = min(D.day_index(pd.Timestamp(Y, 12, 31)), len(D.DATES) - 1)
            daily[yr_start:max(a_day, 0), with_target] = 0.0
            daily[max(a_day, 0):b_day + 1] = grid[max(0, -a_day):]
            daily[b_day + 1:yr_end + 1] = grid[-1]
            if Y in D.TEST_YEARS:
                sc = te[np.isfinite(te.y.to_numpy())]
                parts.append(sc[['season', 'dos', 'county', 'frac', 'y', 'pred', 'd2_now']].assign(year=Y))
                md = INSPECTION[crop]; dos = sr.day_of_season(si, *md)
                if dos is not None:
                    insp.append(sc[sc.dos.eq(dos)].assign(year=Y))
            end = te[np.isfinite(te.y.to_numpy()) & te.dos.eq(n_days - 1)]
            print(f"{crop:9s} {Y}: train {len(tr):,} rows, end-of-season MAE {M.mae(end.pred, end.y):.2f} vs trend {M.mae(0 * end.y, end.y):.2f} pts (n={len(end):,})  {time.time() - t0:.0f} s", flush=True)
        if not parts:
            continue
        p = pd.concat(parts, ignore_index=True); p['region'] = region[p.county.to_numpy()]
        scores[crop], by_region[crop] = {}, {}
        for label, lo, hi in BANDS + [('end of season', 0.999, 1.01)]:
            q = p[(p.frac > lo) & (p.frac <= hi)] if label != 'end of season' else p[p.dos.eq(p.groupby('year').dos.transform('max'))]
            if not len(q):
                continue
            s = {'n': int(len(q)), 'mae_model': M.mae(q.pred, q.y), 'mae_baseline': M.mae(0 * q.y, q.y), 'bias_model': M.bias(q.pred, q.y), 'unit': '% of trend'}
            s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
            scores[crop][label] = s
            by_region[crop][label] = {r: {'n': int(len(g)), 'skill': M.skill(M.mae(g.pred, g.y), M.mae(0 * g.y, g.y))} for r, g in q.groupby('region')}
        if insp:
            ins = pd.concat(insp, ignore_index=True)
            md = INSPECTION[crop]
            il = inspection_list(ins)
            s = scores[crop].get('end of season', {})
            scores[crop][f'{md[0]}/{md[1]} watch list'] = {'n': il['n'], 'mae_model': M.mae(ins.pred, ins.y), 'mae_baseline': M.mae(0 * ins.y, ins.y), 'skill': M.skill(M.mae(ins.pred, ins.y), M.mae(0 * ins.y, ins.y)),
                                                           'decision': M.decide(M.skill(M.mae(ins.pred, ins.y), M.mae(0 * ins.y, ins.y))), 'unit': '% of trend', **{k: v for k, v in il.items() if k != 'n'}}
            notes.append(f"{crop}: on {md[0]}/{md[1]} the model's watch list (year by year, {il.get('list_length', 0):,} counties over the ten years, the D2+ list's length) catches "
                         f"{il.get('catch_model', float('nan')):.0%} losses vs the drought list's {il.get('catch_drought') or float('nan'):.0%} (model ≥ drought in {il.get('years_model_at_least_drought', '?')} years).")
        e = scores[crop].get('end of season', {})
        print(f"{crop:9s} pooled: end-of-season MAE {e.get('mae_model', float('nan')):.2f} vs {e.get('mae_baseline', float('nan')):.2f} (skill {e.get('skill', float('nan')):+.0%}); "
              + '; '.join(f"{k} {v['skill']:+.0%}" for k, v in scores[crop].items() if k != 'end of season'), flush=True)
        p.sample(min(len(p), 1_500_000), random_state=0).to_parquet(OUT / f'backtest_{crop}.parquet', index=False)
        np.save(OUT / f'daily_yield_{crop}.npy', daily)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Alpha · Crop yield', name='In-season yield nowcast', kind='ml',
        algorithm='Gradient-boosted trees (LightGBM, Huber loss with δ = 10 points; L1 cannot take monotone constraints in LightGBM) with monotone constraints, one model per crop, trained on every 7th day of every earlier season' + ('; centered on the training mean anomaly' if a.center else '; fitted on the raw anomaly (centering was tested and biased every prediction low)'),
        target='(final yield ÷ trailing trend − 1) × 100 on day d of the season; the trend is the OLS line known the year before (Alpha Beta, h = 1)', grain='County × crop × day of season', horizon='Every day of the season, to its end',
        features=FEATURES, method=f'LightGBM {dict((k, v) for k, v in __import__("models.alpha_yield.alpha_delta_yield_nowcast.model", fromlist=["PARAMS"]).PARAMS.items() if k not in ("verbose", "n_jobs"))}; monotone −1 on heat days, hot nights, flowering heat, 30-day high departure, VPD, DSCI now, DSCI to date, D2+ weeks. Seasons 2000–2015 by leave-one-year-out for the app channels.',
        baseline='The trend alone (a 0% anomaly).', test='MAE in percentage points by quarter of the season and at season end, rolling origin 2016–2025; the inspection-date watch list, made year by year (lowest predicted anomaly, as many counties as that year\'s D2+ list), judged by losses ≤ −10% caught.',
        scores=scores, by_region=by_region, outputs=[str(OUT / f'daily_yield_{c}.npy') for c in scores], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
