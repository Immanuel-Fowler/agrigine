"""Delta Delta (D3): backtest the fade and the AR(2) against the normal alone for the four storage channels, from origins
Dec 31 of 2015–2024 over the following 365 days; write the 2026–2028 paths; card.

    python -m models.delta_drought.delta_delta_soil_moisture.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D, metrics as M, registry as R
from .model import CHANNELS, LEADS, app_channels, ar2_coefficients, ar2_path, fade_curve, fade_path, normal_through

CODE, WID = 'Delta Delta', 'D3'
OUT = D.OUT / 'delta_delta'
SMOOTH = {'soil': True, 'wb30': False, 'rain30': False, 'dry': False}
ORIGINS = list(range(2015, 2025))
FUTURE_DATES = pd.date_range(f'{D.LAST_YEAR + 1}-01-01', f'{D.LAST_YEAR + 3}-12-31')
# Where this build departs from models/PLAN.md (rendered in BENCHMARKS.md).
DEVIATIONS = [
    "Pulled forward from step 4 to step 4a so the daily layers past 2025 recover the Dec 31 departure (PLAN § 5a #2); the fade is a candidate and the baseline is the normal alone, so the card says what the fade itself is worth.",
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    chans = app_channels(); sl = B.slots(); yrs = D.DATES.year.to_numpy()
    region = B.place().set_index('fips').reindex(list(D.order())).region.to_numpy()
    scores, by_region, notes, future = {}, {}, [], {}
    for ch in CHANNELS:
        arr = chans[ch]; scores[ch], by_region[ch] = {}, {}
        rows = {lab: [] for lab, _, _ in LEADS}
        for Y in ORIGINS:
            N = normal_through(arr, Y, SMOOTH[ch]); dep = arr - N[sl]
            train = yrs <= Y
            r = fade_curve(dep[train]); phi1, phi2 = ar2_coefficients(dep[train])
            o = int(np.where(D.DATES == pd.Timestamp(Y, 12, 31))[0][0])
            leads = min(365, len(D.DATES) - 1 - o)
            truth = dep[o + 1:o + 1 + leads]
            pf = fade_path(dep[o], r, leads); pa = ar2_path(dep[o - 1], dep[o], phi1, phi2, leads)
            for lab, a, b in LEADS:
                s = slice(a - 1, min(b, leads))
                tr = truth[s]; ok = np.isfinite(tr)
                rows[lab].append(pd.DataFrame({'county': np.tile(np.arange(arr.shape[1]), s.stop - s.start)[ok.reshape(-1)], 'y': tr[ok], 'fade': pf[s][ok], 'ar2': pa[s][ok], 'year': Y}))
        for lab, _, _ in LEADS:
            p = pd.concat(rows[lab], ignore_index=True)
            s = {'n': int(len(p)), 'mae_baseline': M.mae(0 * p.y, p.y), 'mae_fade': M.mae(p.fade, p.y), 'mae_ar2': M.mae(p.ar2, p.y), 'unit': {'soil': '% wet', 'wb30': 'mm', 'rain30': 'mm', 'dry': 'days'}[ch]}
            s['skill_fade'] = M.skill(s['mae_fade'], s['mae_baseline']); s['skill_ar2'] = M.skill(s['mae_ar2'], s['mae_baseline'])
            # The AR(2) replaces the fade only where it beats it by 5%; the model MAE is the served candidate's.
            s['variant'] = 'ar2' if M.skill(s['mae_ar2'], s['mae_fade']) >= M.MIN_GAIN else 'fade'
            s['mae_model'] = s[f"mae_{s['variant']}"]; s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill'])
            scores[ch][lab] = s
            p['region'] = region[p.county.to_numpy()]
            by_region[ch][lab] = {rg: {'n': int(len(g)), 'skill': M.skill(M.mae(g[s['variant']], g.y), M.mae(0 * g.y, g.y))} for rg, g in p.groupby('region')}
            print(f"{ch:7s} {lab:13s} n={s['n']:,}  MAE normal {s['mae_baseline']:.2f}  fade {s['mae_fade']:.2f} ({s['skill_fade']:+.0%})  AR2 {s['mae_ar2']:.2f} ({s['skill_ar2']:+.0%})  → {s['variant']} {s['decision']}  {time.time() - t0:.0f} s", flush=True)
        # 2026–2028 from the full record.
        N = normal_through(arr, D.LAST_YEAR, SMOOTH[ch]); dep = arr - N[sl]
        r = fade_curve(dep); phi1, phi2 = ar2_coefficients(dep)
        leads = len(FUTURE_DATES); fslot = np.array([(pd.Timestamp(2000, d.month, d.day) - pd.Timestamp(2000, 1, 1)).days for d in FUTURE_DATES])
        served = {lab: scores[ch][lab]['variant'] for lab, _, _ in LEADS}
        path = np.empty((leads, arr.shape[1]), np.float32)
        pf, pa = fade_path(dep[-1], r, leads), ar2_path(dep[-2], dep[-1], phi1, phi2, leads)
        for lab, a, b in LEADS:
            path[a - 1:b] = (pa if served[lab] == 'ar2' else pf)[a - 1:b]
        path[365:] = 0.0 if all(v == 'fade' for v in served.values()) else path[365:] * 0   # past a year: the normal (r is 0 by then)
        if (r[365:] > 0).any():
            path[365:] = pf[365:]
        value = N[fslot] + path
        if ch in ('soil',): value = np.clip(value, 0, 100)
        if ch in ('rain30', 'dry'): value = np.maximum(value, 0)
        future[ch] = value.astype(np.float32); np.save(OUT / f'future_{ch}.npy', future[ch])
        half = int(np.argmax(r < 0.5)) if (r < 0.5).any() else len(r); zero = int(np.argmax(r == 0)) if (r == 0).any() else len(r)
        notes.append(f"{ch}: fade half-life {half} days, zero after {zero} days; served {served}; future_{ch}.npy (2026–2028, [day][county]).")
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(
        code=CODE, working_id=WID, family='Delta · Drought and water', name='Soil moisture and water balance past the records', kind='stat',
        algorithm='Departure from the calendar-day normal fading from the last recorded day: the measured fade (departure × lag autocorrelation r[L], monotone, 0 under 0.05) or a per-county AR(2) on the departures (Yule–Walker), whichever wins by 5% per lead bucket',
        target='Root-zone soil moisture, 30-day water balance, 30-day rain and days since rain on every day after the records, as the normal plus a fading departure', grain='County × day', horizon='1–365 days past the last recorded day (2026–2028 in the app)',
        features=['the channel\'s departure on the last recorded day (and the day before, for AR(2))', 'the calendar-day normal through the origin', 'the fade curve / AR(2) coefficients fitted on the years through the origin'],
        method='Origins Dec 31 of 2015–2024; normals, fade curves and AR(2) coefficients from the years through each origin only; scored on the 365 days after the origin by lead bucket. Served per channel and lead bucket: AR(2) where it beats the fade by 5%, else the fade; both against the normal alone.',
        baseline='The normal alone (departure 0 from the first day).', test='MAE in the channel\'s unit by lead bucket (1–30, 31–90, 91–180, 181–365 days), pooled over ten origins and every county.',
        scores=scores, by_region=by_region, outputs=[str(OUT / f'future_{ch}.npy') for ch in CHANNELS], notes=notes, deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
