"""Daily weather for every county: Tmax, Tmin, Tavg (°C) and precipitation (mm), 2000–2025.

Source: NOAA nClimGrid-Daily, county averages, on NOAA's open data bucket (no account). One CSV per month
covering all counties; 312 files for 2000–2025. Replaces the per-county ACIS pulls.
Writes data/national/weather/daily_<year>.parquet with columns fips, date, tmax_c, tmin_c, tavg_c, pcpn_mm.
"""
import io
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from common import EXCLUDE_STATES, NAT, YEARS, get, log, write

BASE = 'https://noaa-nclimgrid-daily-pds.s3.amazonaws.com/EpiNOAA/v1-0-0/csv/cty'
OUT = NAT / 'weather'


def month(year, m):
    r = get(f'{BASE}/{year}{m:02d}-scaled.csv', timeout=300)
    df = pd.read_csv(io.StringIO(r.text), dtype={'fips': str}, usecols=['fips', 'date', 'tmax', 'tmin', 'tavg', 'prcp'])
    df = df[~df.fips.str[:2].isin(EXCLUDE_STATES)]
    return df.rename(columns={'tmax': 'tmax_c', 'tmin': 'tmin_c', 'tavg': 'tavg_c', 'prcp': 'pcpn_mm'})


def year(y):
    out = OUT / f'daily_{y}.parquet'
    if out.exists():
        return
    with ThreadPoolExecutor(6) as ex:
        parts = list(ex.map(lambda m: month(y, m), range(1, 13)))
    df = pd.concat(parts, ignore_index=True)
    df['date'] = pd.to_datetime(df.date)
    for c in ('tmax_c', 'tmin_c', 'tavg_c', 'pcpn_mm'):
        df[c] = df[c].astype('float32')
    write(df.sort_values(['fips', 'date']), out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for y in YEARS:
        log(f'nClimGrid {y}')
        year(y)


if __name__ == '__main__':
    main()
