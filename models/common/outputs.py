"""The step-1 forecasts in the shapes `pipeline/build_app.py` writes for the app: season rows for 2026–2028 per crop,
county-wide rows (freeze dates, planting, typical monthly weather), and `predict/index.json` (the model cards and the
serving table for the Predict page). Models never write app files themselves; this module reads their `forecast.parquet`
files and the registry, and the build step calls it with `--with-predictions`.

Every value is either a served model output (where the card's decision is `model`) or the named baseline; the season
status letter for these years is `p`.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import data as D

FUTURE_YEARS = [D.LAST_YEAR + 1, D.LAST_YEAR + 2, D.LAST_YEAR + 3]
# NASS production units per yield unit: corn, soybeans, wheat, sorghum in bushels; cotton 480-lb bales; rice cwt (100 lb).
PRODUCTION_PER_YIELD = {'corn': 1, 'soybeans': 1, 'wheat': 1, 'sorghum': 1, 'cotton': 1 / 480, 'rice': 1 / 100}
DAILY_CHANNELS = {'drought_4w': ('delta_beta', '4w', 'prob'), 'drought_8w': ('delta_beta', '8w', 'prob'),   # channel → (model folder, file suffix, kind)
                  **{f'yield_{k}': ('alpha_delta', f'yield_{c}', 'pct') for c, k in D.CROP_KEY.items()},
                  **{f'loss_{k}': ('alpha_epsilon', f'loss_{c}', 'prob') for c, k in D.CROP_KEY.items()}}
DAILY_SCALE = 10   # a probability p is stored as round(p × 100 × 10): percent with one decimal
TYPICAL_CROP = ['max_drought_severity', 'weeks_in_d2_plus', 'mean_dsci', 'flowering_heat_days', 'longest_dry_spell_days', 'heavy_rain_days']


def _pq(name: str) -> pd.DataFrame:
    return pd.read_parquet(D.OUT / name)


def _scores(slug: str) -> dict:
    return json.loads((D.OUT / slug / 'scores.json').read_text())['scores']


def future_crop_rows(season: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per county × crop × future year with the season columns build_app packs, plus the ranges
    (yield_q10_pct, yield_q90_pct, precip_p10_mm, precip_p90_mm) and status = 'predicted'."""
    season = D.season() if season is None else season
    obs = season[season.year <= D.LAST_YEAR]
    # Alpha Beta: the trend, or the county's expanding mean where the card serves the baseline (sorghum).
    yb = _pq('alpha_beta/forecast.parquet'); dec = _scores('alpha_beta')
    mean = obs[obs.status.eq('reported')].groupby(['fips', 'crop']).yield_per_acre.mean().rename('mean_yield').reset_index()
    yb = yb.merge(mean, on=['fips', 'crop'], how='left')
    yb['served'] = [dec[c][str(h)]['decision'] for c, h in zip(yb.crop, yb.h)]
    yb['yield_per_acre'] = np.where(yb.served.eq('model'), yb.yhat, yb.mean_yield.fillna(yb.yhat))
    yb['yield_anomaly_pct'] = (yb.yield_per_acre / yb.yhat - 1) * 100
    rows = yb[['fips', 'crop', 'year', 'yield_per_acre', 'yield_anomaly_pct']]
    # Alpha Gamma: the served band, as % of the expected yield.
    yg = _pq('alpha_gamma/forecast.parquet')
    yg['yield_q10_pct'] = np.where(yg.served.eq('model'), yg.model_q10_pct, yg.county_q10_pct)
    yg['yield_q90_pct'] = np.where(yg.served.eq('model'), yg.model_q90_pct, yg.county_q90_pct)
    rows = rows.merge(yg[['fips', 'crop', 'year', 'yield_q10_pct', 'yield_q90_pct']], on=['fips', 'crop', 'year'], how='outer')
    # Beta Beta and Beta Gamma: planted acres, the served harvest ratio, production in the crop's NASS unit.
    ac = _pq('beta_beta/forecast.parquet')
    ac['acres_planted'] = np.where(ac.served.eq('model'), ac.acres_model, ac.acres_last)
    ratio = _pq('beta_gamma/forecast.parquet')[['fips', 'crop', 'ratio_served']]
    ac = ac.merge(ratio, on=['fips', 'crop'], how='left')
    ac['acres_harvested'] = ac.acres_planted * ac.ratio_served
    rows = rows.merge(ac[['fips', 'crop', 'year', 'acres_planted', 'acres_harvested']], on=['fips', 'crop', 'year'], how='outer')
    rows['production'] = rows.yield_per_acre * rows.acres_harvested * rows.crop.map(PRODUCTION_PER_YIELD)
    # The production range from Beta Gamma's Monte Carlo (PLAN § 5a #4), in the same NASS unit.
    pr = _pq('beta_gamma/production.parquet')
    if 'production_q10' in pr:
        rows = rows.merge(pr[['fips', 'crop', 'year', 'production_q10', 'production_q90']], on=['fips', 'crop', 'year'], how='left')
    # Gamma Beta: season temperature fields, the trend where served, else the flat mean.
    gb = _pq('gamma_beta/forecast.parquet')
    gb['value'] = np.where(gb.served.eq('model'), gb.trend, gb.flat_mean)
    gb = gb.pivot_table(index=['fips', 'crop', 'year'], columns='target', values='value').reset_index()
    rows = rows.merge(gb, on=['fips', 'crop', 'year'], how='outer')
    # Gamma Gamma: rain as a distribution; the median is the point value, the anomaly is the median against the record's mean.
    gg = _pq('gamma_gamma/forecast.parquet')
    # The point value is the median; the anomaly is 0 (typical) and the range says the rest.
    gg['precip_mm'] = gg.p50_mm; gg['precip_anomaly_pct'] = 0.0
    gg = gg.rename(columns={'p10_mm': 'precip_p10_mm', 'p90_mm': 'precip_p90_mm'})
    rows = rows.merge(gg[['fips', 'crop', 'year', 'precip_mm', 'precip_anomaly_pct', 'precip_p10_mm', 'precip_p90_mm']], on=['fips', 'crop', 'year'], how='outer')
    # Everything no model claims yet is the county's typical season (drought summary, derived weather).
    typ = obs.groupby(['fips', 'crop'])[TYPICAL_CROP].mean().reset_index()
    typ['max_drought_severity'] = obs.groupby(['fips', 'crop']).max_drought_severity.median().round().to_numpy()
    rows = rows.merge(typ, on=['fips', 'crop'], how='left')
    # Zeta Beta: next season's expected insurance payout per cause group (USD), where the card serves it; the 10-year mean otherwise.
    zb = D.OUT / 'zeta_beta' / 'forecast.parquet'
    if zb.exists():
        z = pd.read_parquet(zb); groups = ['drought', 'heat', 'wet', 'hail', 'wind', 'freeze', 'price', 'other']
        z['usd'] = np.where(z.served.eq('model'), z.expected_usd, z.mean_usd); z['g'] = z.cause.map({g: j for j, g in enumerate(groups)})
        piv = z.pivot_table(index=['fips', 'crop', 'year'], columns='g', values='usd').reindex(columns=range(8)).reset_index()
        piv.columns = ['fips', 'crop', 'year'] + [f'ins_{g}' for g in range(8)]
        rows = rows.merge(piv, on=['fips', 'crop', 'year'], how='left')
    # Beta Delta: the irrigated share where it serves (else the last value, filled by build_app).
    bd = D.OUT / 'beta_delta' / 'forecast.parquet'
    if bd.exists():
        b = pd.read_parquet(bd); b['irrigated_share'] = np.where(b.served.eq('model'), b.share_model, b.share_last)
        rows = rows.merge(b[['fips', 'crop', 'year', 'irrigated_share']], on=['fips', 'crop', 'year'], how='left')
    # Delta Epsilon: 2026's drought summary where it serves (weeks in D2+, mean DSCI, worst level); typical otherwise.
    de = D.OUT / 'delta_epsilon' / 'forecast.parquet'
    if de.exists():
        e = pd.read_parquet(de)
        e['weeks_in_d2_plus_m'] = np.where(e.served_weeks.eq('model'), e.weeks_model, np.nan); e['mean_dsci_m'] = np.where(e.served_dsci.eq('model'), e.dsci_model, np.nan); e['max_drought_severity_m'] = np.where(e.served_level.eq('model'), e.level_model, np.nan)
        rows = rows.merge(e[['fips', 'crop', 'year', 'weeks_in_d2_plus_m', 'mean_dsci_m', 'max_drought_severity_m']], on=['fips', 'crop', 'year'], how='left')
        for col in ('weeks_in_d2_plus', 'mean_dsci', 'max_drought_severity'):
            rows[col] = rows[f'{col}_m'].fillna(rows[col]); rows = rows.drop(columns=[f'{col}_m'])
    # Zeta Gamma: damaging storm reports by type where it serves (else the county mean, filled by build_app).
    zg = D.OUT / 'zeta_gamma' / 'forecast.parquet'
    if zg.exists():
        z = pd.read_parquet(zg); z = z[z.served.eq('model')]
        if len(z):
            rows = rows.merge(z[['fips', 'crop', 'year', 'storm_0', 'storm_1', 'storm_2', 'storm_3']], on=['fips', 'crop', 'year'], how='left')
    rows = rows[rows.year.isin(FUTURE_YEARS)].copy()
    rows['status'] = 'predicted'
    return rows


def future_common_rows() -> pd.DataFrame:
    """County × future year: freeze dates (the served median), the safe planting date and frost-free days, spring rain and
    the monthly rain and highs as the county's 2000–2025 means."""
    fz = _pq('epsilon_alpha/forecast.parquet')
    fz['doy'] = np.where(fz.served.eq('model'), fz.model_q50, fz.county_q50)
    fz = fz.pivot_table(index=['fips', 'year'], columns='target', values='doy').reset_index().rename(columns={'spring': 'last_spring_freeze_doy', 'fall': 'first_fall_freeze_doy'})
    pl = _pq('epsilon_alpha/planting.parquet')[['fips', 'year', 'safe_planting_doy', 'frost_free_days']]
    if (D.OUT / 'epsilon_beta' / 'planting.parquet').exists():
        # Epsilon Beta's curve gives the safe date (first spring day at ≤ 10% risk) and the frost-free end; the same for every year.
        pb = _pq('epsilon_beta/planting.parquet')[['fips', 'safe_planting_doy', 'frost_free_days']]
        pl = pd.concat([pb.assign(year=y) for y in FUTURE_YEARS], ignore_index=True)[['fips', 'year', 'safe_planting_doy', 'frost_free_days']]
    rows = fz.merge(pl, on=['fips', 'year'], how='outer')
    freeze = D.freeze(); mo = D.monthly()
    sr = freeze.groupby('fips').spring_rain_mm.mean().rename('spring_rain_mm').reset_index()
    rows = rows.merge(sr, on='fips', how='left')
    mm = mo.groupby(['fips', 'month'])[['rain_mm', 'tmax_mean_c']].mean().reset_index()
    for m in range(1, 13):
        x = mm[mm.month.eq(m)][['fips', 'rain_mm', 'tmax_mean_c']].rename(columns={'rain_mm': f'rain_m{m}', 'tmax_mean_c': f'tmax_m{m}'})
        rows = rows.merge(x, on='fips', how='left')
    # Gamma Beta's monthly targets replace the means where the card serves them (the high on its trend; rain's median).
    gb = _pq('gamma_beta/forecast.parquet'); gb = gb[gb.crop.eq('all')]
    if len(gb):
        gb['value'] = np.where(gb.served.eq('model'), gb.trend, gb.flat_mean)
        piv = gb.pivot_table(index=['fips', 'year'], columns='target', values='value').reset_index()
        rows = rows.merge(piv, on=['fips', 'year'], how='left', suffixes=('', '_gb'))
        for col in [c for c in piv.columns if c.startswith(('tmax_m', 'rain_m'))]:
            rows[col] = rows[f'{col}_gb'].fillna(rows[col]); rows = rows.drop(columns=[f'{col}_gb'])
    return rows[rows.year.isin(FUTURE_YEARS)].copy()


def predict_index() -> dict:
    """The model cards and the serving table in a small JSON for the app's Predict page and profiles."""
    reg = json.loads((D.OUT / 'registry.json').read_text())
    models = []
    for c in reg['cards']:
        targets = []
        for tgt, byh in c['scores'].items():
            for h, s in byh.items():
                err = s.get('mae_model', s.get('pinball_model', s.get('brier_model')))
                base = s.get('mae_baseline', s.get('pinball_baseline', s.get('brier_baseline')))
                targets.append({'t': tgt, 'h': h, 'n': s.get('n'), 'skill': None if s.get('skill') is None else round(s['skill'], 3), 'serves': s.get('decision'),
                                'err': None if err is None else round(err, 3), 'base': None if base is None else round(base, 3), 'unit': s.get('unit'), 'coverage': s.get('coverage'),
                                'auc': s.get('auc'), 'auc_drought': s.get('auc_drought'), 'catch_model': s.get('catch_model'), 'catch_drought': s.get('catch_drought')})
        models.append({'code': c['code'], 'id': c['working_id'], 'name': c['name'], 'family': c['family'], 'kind': c['kind'], 'algorithm': c['algorithm'],
                       'target': c['target'], 'horizon': c['horizon'], 'baseline': c['baseline'], 'test': c['test'], 'run': c.get('run_at'), 'targets': targets, 'deviations': c.get('deviations', [])})
    return {'years': FUTURE_YEARS, 'observedThrough': D.LAST_YEAR, 'builtAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'models': models}


def predict_index_with_daily(daily_layout: dict | None, static_layout: dict | None = None) -> dict:
    ix = predict_index()
    if daily_layout:
        ix['daily'] = daily_layout
    if static_layout:
        ix['static'] = static_layout
    return ix


def daily_predictions() -> dict | None:
    """The day-by-day prediction channels as {year: int16 [channel][county][day of year]} for 2000–2028, plus the layout
    for predict/index.json, or None when no daily model has run. 2000–2025 are each year's leave-one-year-out prediction;
    2026–2028 the fade where a model has one (drought chance), missing otherwise (the in-season channels need the season's
    weather). Probabilities and anomalies are both stored as percent × 10."""
    import numpy as np
    chans = [c for c, (slug, suffix, kind) in DAILY_CHANNELS.items() if (D.OUT / slug / f'daily_{suffix}.npy').exists()]
    if not chans:
        return None
    MISSING = -32768
    years = {}
    rec = {c: np.load(D.OUT / DAILY_CHANNELS[c][0] / f'daily_{DAILY_CHANNELS[c][1]}.npy', mmap_mode='r') for c in chans}
    fut = {c: (np.load(p, mmap_mode='r') if (p := D.OUT / DAILY_CHANNELS[c][0] / f'future_{DAILY_CHANNELS[c][1]}.npy').exists() else None) for c in chans}
    rec_years = D.DATES.year.to_numpy()
    fut_dates = pd.date_range(f'{D.LAST_YEAR + 1}-01-01', f'{D.LAST_YEAR + 3}-12-31'); fut_years = fut_dates.year.to_numpy()
    n_c = next(iter(rec.values())).shape[1]
    def pack(a, kind):
        v = np.asarray(a, np.float32) * (100 if kind == 'prob' else 1) * DAILY_SCALE
        return np.where(np.isfinite(v), np.clip(np.round(v), -32767, 32767), MISSING).astype('<i2')
    for y in D.YEARS + FUTURE_YEARS:
        if y <= D.LAST_YEAR:
            mask = rec_years == y
            years[y] = np.stack([pack(rec[c][mask].T, DAILY_CHANNELS[c][2]) for c in chans])     # [channel][county][day]
        else:
            mask = fut_years == y
            years[y] = np.stack([pack(fut[c][mask].T, DAILY_CHANNELS[c][2]) if fut[c] is not None else np.full((n_c, int(mask.sum())), MISSING, '<i2') for c in chans])
    return {'years': years, 'layout': {'channels': chans, 'scale': DAILY_SCALE, 'missing': MISSING, 'unit': '%'}}


def daily_future() -> dict | None:
    """The daily weather channels for 2026–2028 as {year: {app channel: float32 [county][day of year]}}: the storage
    channels (soil, wb30, rain30, dry) from Delta Delta's faded paths, every other channel its calendar-day normal
    (single-day weather has no memory). None until Delta Delta has run. build_app packs them with its own scales."""
    import numpy as np
    from . import blocks as B
    paths = {ch: D.OUT / 'delta_delta' / f'future_{ch}.npy' for ch in ('soil', 'wb30', 'rain30', 'dry')}
    if not all(p.exists() for p in paths.values()):
        return None
    fut = pd.date_range(f'{D.LAST_YEAR + 1}-01-01', f'{D.LAST_YEAR + 3}-12-31'); fyears = fut.year.to_numpy()
    fslot = np.array([(pd.Timestamp(2000, d.month, d.day) - pd.Timestamp(2000, 1, 1)).days for d in fut])
    sl = B.slots()
    def normal(arr, smooth):
        out = np.full((366, arr.shape[1]), np.nan, np.float32)
        for s in range(366):
            m = sl == s
            out[s] = np.nanmean(arr[m], axis=0)
        if smooth:
            pad = np.concatenate([out[-7:], out, out[:7]]); out = np.stack([np.nanmean(pad[s:s + 15], axis=0) for s in range(366)])
        return out
    base = {'tmax': ('tmax_c', True), 'tmin': ('tmin_c', True), 'pcpn': ('pcpn_mm', False), 'vpd': ('vpd_kpa', True), 'et0': ('et0_mm', True), 'srad': ('srad_wm2', True), 'wind': ('wind_ms', True), 'rh': ('rh_pct', True)}
    series = {}
    for ch, (src, smooth) in base.items():
        series[ch] = normal(np.asarray(D.daily(src)), smooth)[fslot]
    rain7 = pd.DataFrame(np.asarray(D.daily('pcpn_mm'))).rolling(7, min_periods=7).sum().to_numpy(np.float32)
    series['rain7'] = normal(rain7, False)[fslot]
    for ch, p in paths.items():
        series[ch] = np.load(p)
    return {int(y): {ch: series[ch][fyears == y].T for ch in series} for y in sorted(set(fyears))}


def static_channels() -> dict | None:
    """Calendar channels that do not change by year, as int16 [channel][county][slot 0–365] in county order: the frost
    risk by date from Epsilon Beta (% × 10). None until it has run."""
    import numpy as np
    chans = {}
    for name, t in (('frost_spring', 'spring'), ('frost_fall', 'fall')):
        p = D.OUT / 'epsilon_beta' / f'risk_{t}.npy'
        if not p.exists():
            return None
        risk = np.load(p); fips = pd.read_parquet(D.OUT / 'epsilon_beta' / f'risk_{t}_fips.parquet').fips.to_numpy()
        pos = D.order(); out = np.full((len(pos), 366), np.nan, np.float32)
        idx = np.array([pos.get(f, -1) for f in fips]); ok = idx >= 0
        out[idx[ok]] = risk[ok]
        chans[name] = out
    MISSING = -32768
    def pack(a):
        v = np.asarray(a, np.float32) * DAILY_SCALE
        return np.where(np.isfinite(v), np.clip(np.round(v), 0, 32767), MISSING).astype('<i2')
    return {'array': np.stack([pack(chans[c]) for c in chans]), 'layout': {'channels': list(chans), 'scale': DAILY_SCALE, 'missing': MISSING, 'days': 366, 'unit': '%'}}


def drought_future() -> dict | None:
    """Delta Gamma's weekly maps past the records: {'weeks': [dates], 'level': int16 [week][county], 'dsci': float32
    [week][county]} in county order, or None until it has run."""
    import json as _json
    import numpy as np
    p = D.OUT / 'delta_gamma'
    if not (p / 'future_dsci.npy').exists():
        return None
    return {'weeks': _json.loads((p / 'future_weeks.json').read_text()), 'level': np.load(p / 'future_level.npy'), 'dsci': np.load(p / 'future_dsci.npy')}
