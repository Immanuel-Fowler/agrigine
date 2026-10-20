"""The shared feature blocks (PLAN.md § 3.2). Built once from data/national/, cached as parquet, reused by every model.

  S place     county: soil, NCCPI, position, state, climate region
  L history   county × crop × year T: lags, expanding mean, trailing trend (through T only), volatility, state slope
  U land use  county × crop × year: acres, harvest ratio, irrigated share, crop mix
  C normal    county × calendar slot: the 2000–2025 normal for a daily channel (±7-day smoothing)
  W / D       county × crop × day-of-season cubes for the in-season models (built per crop on demand)

Everything in L is computed from seasons ≤ T, so a model predicting T+h never sees its answer.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data as D

CACHE = D.OUT / 'blocks'


def _cached(name: str, build):
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f'{name}.parquet'
    if p.exists():
        return pd.read_parquet(p)
    df = build()
    df.to_parquet(p, index=False)
    return df


# ---------- S · place ----------

def place() -> pd.DataFrame:
    def build():
        c = D.counties()[['fips', 'state', 'region', 'lon', 'lat', 'land_km2']]
        s = D.soil()
        return c.merge(s, on='fips', how='left')
    return _cached('S_place', build)


# ---------- L · history ----------

def history(target: str = 'yield_per_acre', window: int = 15, min_pts: int = 6) -> pd.DataFrame:
    """For every county × crop × origin year T: target at T, T−1, T−2; expanding mean and count; trailing trend level
    and slope at T (OLS through the reported seasons in (T−window, T], at least min_pts); volatility (SD of the
    residuals from that line); the state's median slope through T. Vectorized over every county × crop at once."""
    def build():
        s = D.season()[['fips', 'crop', 'year', target, 'status']].copy()
        s[target] = s[target].where(s.status.eq('reported'))
        wide = s.pivot_table(index=['fips', 'crop'], columns='year', values=target, aggfunc='first').reindex(columns=D.YEARS)
        keys = wide.index.to_frame(index=False)
        Y = wide.to_numpy(float); X = np.array(D.YEARS, float)[None, :]
        G, T = Y.shape
        fin = np.isfinite(Y); Y0 = np.nan_to_num(Y)
        cum, cnt = np.cumsum(Y0, 1), np.cumsum(fin, 1)
        level = np.full((G, T), np.nan); slope = np.full((G, T), np.nan); npts = np.zeros((G, T), int); vol = np.full((G, T), np.nan)
        for i, t in enumerate(D.YEARS):
            M = fin & (X <= t) & (X > t - window)
            n = M.sum(1); Sx = (M * X).sum(1); Sy = (M * Y0).sum(1); Sxx = (M * X * X).sum(1); Sxy = (M * X * Y0).sum(1); Syy = (M * Y0 * Y0).sum(1)
            den = n * Sxx - Sx ** 2
            ok = (n >= min_pts) & (den > 0)
            b = np.where(ok, (n * Sxy - Sx * Sy) / np.where(den == 0, 1, den), np.nan)
            a = np.where(ok, (Sy - b * Sx) / np.where(n == 0, 1, n), np.nan)
            level[:, i] = a + b * t; slope[:, i] = b; npts[:, i] = n
            sse = Syy - a * Sy - b * Sxy
            vol[:, i] = np.where(ok & (n >= 3), np.sqrt(np.maximum(sse, 0) / np.maximum(n - 2, 1)), np.nan)
        rows = pd.DataFrame({
            'fips': np.repeat(keys.fips.to_numpy(), T), 'crop': np.repeat(keys.crop.to_numpy(), T), 'year': np.tile(D.YEARS, G),
            'y_t0': Y.reshape(-1), 'y_t1': np.concatenate([np.full((G, 1), np.nan), Y[:, :-1]], 1).reshape(-1), 'y_t2': np.concatenate([np.full((G, 2), np.nan), Y[:, :-2]], 1).reshape(-1),
            'mean_through': np.where(cnt > 0, cum / np.maximum(cnt, 1), np.nan).reshape(-1), 'n_through': cnt.reshape(-1),
            'trend_level': level.reshape(-1), 'trend_slope': slope.reshape(-1), 'trend_n': npts.reshape(-1), 'volatility': vol.reshape(-1),
        })
        st = dict(zip(D.counties().fips, D.counties().state))
        rows['state'] = rows.fips.map(st)
        state_slope = rows.groupby(['state', 'crop', 'year']).trend_slope.median().rename('state_slope').reset_index()
        return rows.merge(state_slope, on=['state', 'crop', 'year'], how='left')
    return _cached(f'L_history_{target}', build)


# ---------- U · land use ----------

def land_use() -> pd.DataFrame:
    def build():
        n = D.nass()
        allp = n[n.practice.eq('all')][['fips', 'crop', 'year', 'acres_planted', 'acres_harvested', 'yield_per_acre']]
        irr = n[n.practice.ne('all')].pivot_table(index=['fips', 'crop', 'year'], columns='practice', values=['acres_harvested', 'yield_per_acre']).reset_index()
        irr.columns = ['fips', 'crop', 'year', 'ah_irr', 'ah_non', 'y_irr', 'y_non']
        u = allp.merge(irr, on=['fips', 'crop', 'year'], how='left')
        u['harvest_ratio'] = (u.acres_harvested / u.acres_planted).clip(0, 1)
        u['irrigated_share'] = (u.ah_irr / u.acres_harvested).clip(0, 1)
        total = u.groupby(['fips', 'year']).acres_planted.transform('sum')
        u['crop_mix'] = u.acres_planted / total
        return u[['fips', 'crop', 'year', 'acres_planted', 'acres_harvested', 'harvest_ratio', 'irrigated_share', 'y_irr', 'y_non', 'crop_mix']]
    return _cached('U_land_use', build)


# ---------- C · normal ----------

def slots() -> np.ndarray:
    """Calendar slot (0–365 on a leap-year calendar) of every day in data.DATES."""
    return np.array([(pd.Timestamp(2000, d.month, d.day) - pd.Timestamp(2000, 1, 1)).days for d in D.DATES])


def normal(channel: str, through_year: int = D.LAST_YEAR, smooth=True) -> np.ndarray:
    """[slot][county] mean of a daily channel over 2000..through_year, smoothed ±7 days. `through_year` < 2025 gives
    a leakage-free normal for a strict backtest."""
    a = D.daily(channel); sl = slots(); yrs = D.DATES.year.to_numpy()
    keep = yrs <= through_year
    out = np.full((366, a.shape[1]), np.nan, np.float32)
    for s in range(366):
        m = keep & (sl == s)
        if m.any():
            out[s] = np.nanmean(a[m], axis=0)
    if smooth:
        pad = np.concatenate([out[-7:], out, out[:7]])
        out = np.stack([np.nanmean(pad[s:s + 15], axis=0) for s in range(366)])
    return out


# ---------- W / D · the in-season daily cube ----------

CUBE_FEATURES = ['frac', 'rain_std', 'rain_std_anom', 'gdd_std', 'gdd_std_anom', 'heat_std', 'hotnight_std', 'flower_heat',
                 'tmax30', 'tmax30_anom', 'rain30_anom', 'wb30', 'wb30_anom', 'vpd30', 'soil_now', 'soil_anom', 'soil_std',
                 'dsci_now', 'dsci_std', 'd2_weeks_std']


def drought_daily() -> tuple[np.ndarray, np.ndarray]:
    """[day][county] DSCI and D2+ flag (share > 1%), the weekly map in effect each day."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p1, p2 = CACHE / 'dsci_daily.npy', CACHE / 'd2flag_daily.npy'
    if p1.exists() and p2.exists():
        return np.load(p1, mmap_mode='r'), np.load(p2, mmap_mode='r')
    d = D.drought_weekly(); pos = D.order()
    weeks = sorted(d.map_date.unique())
    dsci_w = d.pivot_table(index='map_date', columns='fips', values='dsci').reindex(columns=list(pos))
    d2_w = d.assign(d2=(d[['D2', 'D3', 'D4']].sum(axis=1) > 1).astype(float)).pivot_table(index='map_date', columns='fips', values='d2').reindex(columns=list(pos))
    # The map in effect on each day is the latest map dated on or before it.
    wi = np.searchsorted(pd.to_datetime(pd.Index(weeks)).to_numpy().astype('datetime64[ns]'), D.DATES.to_numpy().astype('datetime64[ns]'), side='right') - 1
    dsci = np.where(wi[:, None] >= 0, dsci_w.to_numpy(np.float32)[np.maximum(wi, 0)], np.nan).astype(np.float32)
    d2 = np.where(wi[:, None] >= 0, d2_w.to_numpy(np.float32)[np.maximum(wi, 0)], np.nan).astype(np.float32)
    np.save(p1, dsci); np.save(p2, d2)
    return np.load(p1, mmap_mode='r'), np.load(p2, mmap_mode='r')


def season_cube(crop: str) -> tuple[np.ndarray, np.ndarray]:
    """[feature][season][day of season][county] float16, plus [season][day] date indexes (−1 past the season's end).
    Cached as .npy per crop (wheat ≈ 1.2 GB in float16)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p, pi = CACHE / f'cube_{crop}.npy', CACHE / f'cube_{crop}_days.npy'
    if p.exists() and pi.exists():
        return np.load(p, mmap_mode='r'), np.load(pi)
    (sm, sd), (em, ed), before, base, cap, fm = D.WINDOWS[crop]
    tmax, tmin, rain = D.daily('tmax_c'), D.daily('tmin_c'), D.daily('pcpn_mm')
    vpd, et0, soilm = D.daily('vpd_kpa'), D.daily('et0_mm'), D.daily('soil_wetness_pct')
    dsci, d2 = drought_daily()
    sl = slots(); n_c = tmax.shape[1]
    # 30-day sums and means, computed once over all days
    rain30 = pd.DataFrame(np.asarray(rain)).rolling(30, min_periods=30).sum().to_numpy(np.float32)
    tmax30 = pd.DataFrame(np.asarray(tmax)).rolling(30, min_periods=30).mean().to_numpy(np.float32)
    wb30 = (rain30 - pd.DataFrame(np.asarray(et0)).rolling(30, min_periods=30).sum().to_numpy(np.float32)).astype(np.float32)
    vpd30 = pd.DataFrame(np.asarray(vpd)).rolling(30, min_periods=30).mean().to_numpy(np.float32)
    N = {name: normal_of(arr) for name, arr in (('tmax30', tmax30), ('rain30', rain30), ('wb30', wb30), ('soil', np.asarray(soilm)))}
    lengths = [D.season_days(crop, y)[1] - D.season_days(crop, y)[0] + 1 for y in D.YEARS]
    n = max(lengths)
    cube = np.full((len(CUBE_FEATURES), len(D.YEARS), n, n_c), np.nan, np.float16)
    days = np.full((len(D.YEARS), n), -1, int)
    F = {f: j for j, f in enumerate(CUBE_FEATURES)}
    for si, y in enumerate(D.YEARS):
        a, b = D.season_days(crop, y); m = b - a + 1; s = slice(a, b + 1)
        if a < 0:
            continue        # winter wheat 2000 starts in fall 1999, before the record: no cube for that season
        dd = np.arange(1, m + 1, dtype=np.float32)[:, None]
        tx, tn, pr = np.asarray(tmax[s]), np.asarray(tmin[s]), np.asarray(rain[s])
        gdd = np.clip((np.minimum(tx, cap) + np.maximum(tn, base)) / 2 - base, 0, None)
        put = lambda f, v: cube[F[f], si, :m].__setitem__(slice(None), v.astype(np.float16))
        put('frac', np.broadcast_to(dd / m, (m, n_c)))
        put('rain_std', np.nancumsum(pr, 0)); put('gdd_std', np.nancumsum(gdd, 0))
        put('heat_std', np.cumsum(tx >= 35, 0)); put('hotnight_std', np.cumsum(tn >= 22, 0))
        flower = (D.DATES[s].month.to_numpy() == fm)[:, None]
        put('flower_heat', np.cumsum((tx >= 32) & flower, 0))
        put('tmax30', tmax30[s]); put('tmax30_anom', tmax30[s] - N['tmax30'][sl[s]])
        put('rain30_anom', rain30[s] - N['rain30'][sl[s]]); put('wb30', wb30[s]); put('wb30_anom', wb30[s] - N['wb30'][sl[s]])
        put('vpd30', vpd30[s]); put('soil_now', np.asarray(soilm[s])); put('soil_anom', np.asarray(soilm[s]) - N['soil'][sl[s]])
        put('soil_std', np.nancumsum(np.asarray(soilm[s]), 0) / dd)
        put('dsci_now', np.asarray(dsci[s])); put('dsci_std', np.nancumsum(np.nan_to_num(np.asarray(dsci[s])), 0) / dd)
        put('d2_weeks_std', np.nancumsum(np.nan_to_num(np.asarray(d2[s])), 0) / 7)
        days[si, :m] = np.arange(a, b + 1)
    # season-to-date rain and GDD against their own normal at the same day of season
    for f in ('rain_std', 'gdd_std'):
        v = cube[F[f]].astype(np.float32)
        cube[F[f + '_anom']] = (v - np.nanmean(v, axis=0, keepdims=True)).astype(np.float16)
    np.save(p, cube); np.save(pi, days)
    return np.load(p, mmap_mode='r'), np.load(pi)


def normal_of(arr: np.ndarray) -> np.ndarray:
    """[slot][county] smoothed mean of an already-computed daily array (for the 30-day channels)."""
    sl = slots()
    out = np.full((366, arr.shape[1]), np.nan, np.float32)
    for s in range(366):
        m = sl == s
        out[s] = np.nanmean(arr[m], axis=0)
    pad = np.concatenate([out[-7:], out, out[:7]])
    return np.stack([np.nanmean(pad[s:s + 15], axis=0) for s in range(366)])


def cube_rows(cube: np.ndarray, seasons: list[int], days: np.ndarray) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray]:
    """A long table of the cube for given season indexes and days of season: features, plus season, day and county indexes."""
    n_c = cube.shape[3]
    sel = {f: cube[j][np.ix_(seasons, days)].astype(np.float32).reshape(-1) for j, f in enumerate(CUBE_FEATURES)}
    s_idx, d_idx, c_idx = np.meshgrid(seasons, days, np.arange(n_c), indexing='ij')
    return pd.DataFrame(sel), s_idx.reshape(-1), d_idx.reshape(-1), c_idx.reshape(-1)


# ---------- Delta: the drought state of every county on every day ----------
DROUGHT_FEATURES = ['dsci_now', 'd2_now', 'dsci_chg28', 'rain30_anom', 'wb30', 'wb30_anom', 'soil_now', 'soil_anom', 'tmax30_anom', 'vpd30']


def drought_cube() -> np.ndarray:
    """[feature][day][county] float16 of DROUGHT_FEATURES for every day 2000–2025: the drought map in effect, its 28-day
    change, and the 30-day rain, water balance, soil moisture, high temperature and air dryness with their departures
    from the calendar-day normal. Cached as drought_cube.npy (≈ 600 MB)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / 'drought_cube.npy'
    if p.exists():
        return np.load(p, mmap_mode='r')
    tmax, rain, vpd, et0, soilm = D.daily('tmax_c'), D.daily('pcpn_mm'), D.daily('vpd_kpa'), D.daily('et0_mm'), D.daily('soil_wetness_pct')
    dsci, d2 = drought_daily(); sl = slots()
    rain30 = pd.DataFrame(np.asarray(rain)).rolling(30, min_periods=30).sum().to_numpy(np.float32)
    tmax30 = pd.DataFrame(np.asarray(tmax)).rolling(30, min_periods=30).mean().to_numpy(np.float32)
    wb30 = (rain30 - pd.DataFrame(np.asarray(et0)).rolling(30, min_periods=30).sum().to_numpy(np.float32)).astype(np.float32)
    vpd30 = pd.DataFrame(np.asarray(vpd)).rolling(30, min_periods=30).mean().to_numpy(np.float32)
    N = {name: normal_of(arr) for name, arr in (('tmax30', tmax30), ('rain30', rain30), ('wb30', wb30), ('soil', np.asarray(soilm)))}
    ds = np.asarray(dsci); chg = np.full_like(ds, np.nan); chg[28:] = ds[28:] - ds[:-28]
    cube = np.stack([ds, np.asarray(d2), chg, rain30 - N['rain30'][sl], wb30, wb30 - N['wb30'][sl], np.asarray(soilm), np.asarray(soilm) - N['soil'][sl],
                     tmax30 - N['tmax30'][sl], vpd30]).astype(np.float16)
    np.save(p, cube)
    return np.load(p, mmap_mode='r')


def drought_labels(horizon_days: int) -> np.ndarray:
    """[day][county] 1 if any Drought Monitor map in the next `horizon_days` days (from tomorrow) shows D2+ on > 1% of the
    county, 0 if none, NaN where the window runs past the record. Cached."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f'drought_label_{horizon_days}.npy'
    if p.exists():
        return np.load(p, mmap_mode='r')
    _, d2 = drought_daily()
    fwd = pd.DataFrame(np.asarray(d2)).rolling(horizon_days, min_periods=1).max().shift(-horizon_days).to_numpy(np.float32)
    fwd[len(fwd) - horizon_days:] = np.nan
    np.save(p, fwd)
    return np.load(p, mmap_mode='r')
