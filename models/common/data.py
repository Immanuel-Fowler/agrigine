"""Loaders for data/national/, with the county order the app uses so every output lines up with its files.

Every table comes back as pandas with `fips` as text. Daily tables are turned into [day][county] float32 arrays once
and cached under models/outputs/cache/ as .npy, memory-mapped on later loads.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
NAT = REPO / 'data' / 'national'
OUT = REPO / 'models' / 'outputs'
CACHE = OUT / 'cache'
FIRST_YEAR, LAST_YEAR = 2000, 2025
YEARS = list(range(FIRST_YEAR, LAST_YEAR + 1))
TEST_YEARS = list(range(2016, 2026))
CROPS = ['corn', 'soybeans', 'wheat', 'sorghum', 'cotton', 'rice']
CROP_KEY = {'corn': 'C', 'soybeans': 'S', 'wheat': 'W', 'sorghum': 'G', 'cotton': 'T', 'rice': 'R'}
YIELD_UNIT = {'corn': 'bu/ac', 'soybeans': 'bu/ac', 'wheat': 'bu/ac', 'sorghum': 'bu/ac', 'cotton': 'lb/ac', 'rice': 'lb/ac'}
# Season windows: start (month, day), end (month, day), starts the year before harvest, GDD base, cap, flowering month
WINDOWS = {
    'corn': ((5, 1), (9, 30), False, 10, 30, 7), 'soybeans': ((5, 1), (10, 31), False, 10, 30, 8),
    'wheat': ((9, 1), (6, 30), True, 0, 26, 5), 'sorghum': ((6, 1), (10, 31), False, 10, 38, 8),
    'cotton': ((4, 15), (10, 31), False, 15.6, 35, 7), 'rice': ((4, 1), (9, 30), False, 10, 35, 7),
}
# NOAA climate regions, a categorical coarser than 49 states.
CLIMATE_REGION = {
    'Northeast': ['CT', 'DE', 'ME', 'MD', 'MA', 'NH', 'NJ', 'NY', 'PA', 'RI', 'VT', 'DC'],
    'Southeast': ['AL', 'FL', 'GA', 'NC', 'SC', 'VA'], 'Ohio Valley': ['IL', 'IN', 'KY', 'MO', 'OH', 'TN', 'WV'],
    'Upper Midwest': ['IA', 'MI', 'MN', 'WI'], 'South': ['AR', 'KS', 'LA', 'MS', 'OK', 'TX'],
    'Northern Plains': ['MT', 'NE', 'ND', 'SD', 'WY'], 'Southwest': ['AZ', 'CO', 'NM', 'UT'],
    'Northwest': ['ID', 'OR', 'WA'], 'West': ['CA', 'NV'],
}
REGION_OF = {st: r for r, sts in CLIMATE_REGION.items() for st in sts}
DATES = pd.date_range('2000-01-01', '2025-12-31')
WEATHER_CHANNELS = ['tmax_c', 'tmin_c', 'tavg_c', 'pcpn_mm']
POWER_CHANNELS = ['vpd_kpa', 'et0_mm', 'srad_wm2', 'wind_ms', 'rh_pct', 'soil_wetness_pct']


def _pq(path: str | Path) -> pd.DataFrame:
    df = pd.read_parquet(NAT / path)
    if 'fips' in df:
        df['fips'] = df['fips'].astype(str)
    return df


@lru_cache(maxsize=1)
def counties() -> pd.DataFrame:
    """Every county in the app's order: fips, county, state, state_name, lon, lat, land_km2, region."""
    c = _pq('counties/counties.parquet').sort_values('fips').reset_index(drop=True)
    c['region'] = c.state.map(REGION_OF).fillna('Other')
    return c


@lru_cache(maxsize=1)
def order() -> dict[str, int]:
    return {f: j for j, f in enumerate(counties().fips)}


@lru_cache(maxsize=1)
def season() -> pd.DataFrame:
    """County × crop × year: yields, acres, production, season weather and drought (pipeline/derive.py)."""
    return _pq('season/season.parquet')


@lru_cache(maxsize=1)
def nass() -> pd.DataFrame:
    return _pq('nass/nass_county.parquet')


@lru_cache(maxsize=1)
def soil() -> pd.DataFrame:
    return _pq('soil/soil_county.parquet')


@lru_cache(maxsize=1)
def freeze() -> pd.DataFrame:
    return _pq('season/freeze.parquet')


@lru_cache(maxsize=1)
def monthly() -> pd.DataFrame:
    return _pq('season/monthly.parquet')


@lru_cache(maxsize=1)
def drought_weekly() -> pd.DataFrame:
    d = _pq('drought/drought_weekly.parquet')
    d['map_date'] = pd.to_datetime(d.map_date)
    return d


@lru_cache(maxsize=1)
def insurance() -> pd.DataFrame:
    return _pq('insurance/cause_of_loss.parquet')


@lru_cache(maxsize=1)
def storms() -> pd.DataFrame:
    s = _pq('storms/storm_events.parquet')
    s['date'] = pd.to_datetime(s.date)
    return s


def modis() -> pd.DataFrame | None:
    p = NAT / 'modis' / 'modis_county.parquet'
    return _pq(p) if p.exists() else None


def daily(channel: str) -> np.ndarray:
    """A daily channel as [day][county] float32 for 2000-01-01..2025-12-31, cached as .npy (memmapped)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f'daily_{channel}.npy'
    if p.exists():
        return np.load(p, mmap_mode='r')
    src, col = ('weather', channel) if channel in WEATHER_CHANNELS else ('power', channel)
    pos = order()
    di = {d: i for i, d in enumerate(DATES)}
    arr = np.full((len(DATES), len(pos)), np.nan, np.float32)
    for y in YEARS:
        f = NAT / src / f'daily_{y}.parquet'
        if not f.exists():
            continue
        df = pd.read_parquet(f, columns=['fips', 'date', col])
        r = df.date.map(di).to_numpy(); c = df.fips.astype(str).map(pos).to_numpy()
        ok = np.isfinite(r) & np.isfinite(c)
        arr[r[ok].astype(int), c[ok].astype(int)] = df[col].to_numpy()[ok]
    np.save(p, arr)
    return np.load(p, mmap_mode='r')


def day_index(ts: pd.Timestamp) -> int:
    return (ts - DATES[0]).days


def season_days(crop: str, year: int) -> tuple[int, int]:
    """First and last day index (in DATES) of a crop's season in a harvest year."""
    (sm, sd), (em, ed), before, *_ = WINDOWS[crop]
    return day_index(pd.Timestamp(year - 1 if before else year, sm, sd)), day_index(pd.Timestamp(year, em, ed))
