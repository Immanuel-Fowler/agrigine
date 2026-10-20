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
    rows = fz.merge(pl, on=['fips', 'year'], how='outer')
    freeze = D.freeze(); mo = D.monthly()
    sr = freeze.groupby('fips').spring_rain_mm.mean().rename('spring_rain_mm').reset_index()
    rows = rows.merge(sr, on='fips', how='left')
    mm = mo.groupby(['fips', 'month'])[['rain_mm', 'tmax_mean_c']].mean().reset_index()
    for m in range(1, 13):
        x = mm[mm.month.eq(m)][['fips', 'rain_mm', 'tmax_mean_c']].rename(columns={'rain_mm': f'rain_m{m}', 'tmax_mean_c': f'tmax_m{m}'})
        rows = rows.merge(x, on='fips', how='left')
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
                       'target': c['target'], 'horizon': c['horizon'], 'baseline': c['baseline'], 'test': c['test'], 'run': c.get('run_at'), 'targets': targets})
    return {'years': FUTURE_YEARS, 'observedThrough': D.LAST_YEAR, 'builtAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'models': models}


def predict_index_with_daily(daily_layout: dict | None) -> dict:
    ix = predict_index()
    if daily_layout:
        ix['daily'] = daily_layout
    return ix


def daily_predictions() -> dict | None:
    """The day-by-day prediction channels as {year: int16 [channel][county][day of year]} for 2000–2028, plus the layout
    for predict/index.json, or None when no daily model has run. 2000–2025 are each year's leave-one-year-out prediction;
    2026–2028 the fade."""
    import numpy as np
    chans = [c for c, (slug, h) in DAILY_CHANNELS.items() if (D.OUT / slug / f'daily_{h}.npy').exists()]
    if not chans:
        return None
    MISSING = -32768
    years = {}
    rec = {c: np.load(D.OUT / DAILY_CHANNELS[c][0] / f'daily_{DAILY_CHANNELS[c][1]}.npy', mmap_mode='r') for c in chans}
    fut = {c: np.load(D.OUT / DAILY_CHANNELS[c][0] / f'future_{DAILY_CHANNELS[c][1]}.npy', mmap_mode='r') for c in chans}
    rec_years = D.DATES.year.to_numpy()
    fut_dates = pd.date_range(f'{D.LAST_YEAR + 1}-01-01', f'{D.LAST_YEAR + 3}-12-31'); fut_years = fut_dates.year.to_numpy()
    def pack(a):
        v = np.asarray(a, np.float32) * 100 * DAILY_SCALE
        return np.where(np.isfinite(v), np.clip(np.round(v), 0, 32767), MISSING).astype('<i2')
    for y in D.YEARS + FUTURE_YEARS:
        src, mask = (rec, rec_years == y) if y <= D.LAST_YEAR else (fut, fut_years == y)
        years[y] = np.stack([pack(src[c][mask].T) for c in chans])     # [channel][county][day]
    return {'years': years, 'layout': {'channels': chans, 'scale': DAILY_SCALE, 'missing': MISSING, 'unit': '%'}}
