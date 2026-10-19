"""Weekly Drought Monitor maps for every county: share of the county in each category, 2000–2025.

Source: U.S. Drought Monitor data services (National Drought Mitigation Center), public API, no account.
One request per state returns every county's weekly percentages for the whole period.
Writes data/national/drought/drought_weekly.parquet: fips, map_date, none_pct, D0..D4 (percent of area), dsci.
"""
import io

import pandas as pd

from common import FIRST_YEAR, LAST_YEAR, NAT, counties, get, log, save_failures, write

API = 'https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent'
OUT = NAT / 'drought'


def state(code):
    r = get(API, params={'aoi': code, 'startdate': f'1/1/{FIRST_YEAR}', 'enddate': f'12/31/{LAST_YEAR}', 'statisticsType': '1'}, timeout=180)
    df = pd.read_csv(io.StringIO(r.text), dtype={'FIPS': str})       # the state query answers as CSV
    df = df.rename(columns={'FIPS': 'fips', 'MapDate': 'map_date', 'None': 'none_pct'})[['fips', 'map_date', 'none_pct', 'D0', 'D1', 'D2', 'D3', 'D4']]
    df['fips'] = df.fips.astype(str).str.zfill(5)
    df['map_date'] = pd.to_datetime(df.map_date.astype(str), format='%Y%m%d')
    for c in ('none_pct', 'D0', 'D1', 'D2', 'D3', 'D4'):
        df[c] = df[c].astype('float32')
    # The Drought Monitor's categories are cumulative (D0 includes D1..D4); DSCI = sum of exclusive shares × level.
    ex = [df.D0 - df.D1, df.D1 - df.D2, df.D2 - df.D3, df.D3 - df.D4, df.D4]
    df['dsci'] = sum((k + 1) * e for k, e in enumerate(ex)).round(1).astype('float32')
    return df


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / 'drought_weekly.parquet'
    c = counties()
    parts, failures = [], []
    for code in sorted(c.state.unique()):
        part = OUT / f'_{code}.parquet'
        if part.exists():
            parts.append(pd.read_parquet(part)); continue
        try:
            df = state(code)
            df.to_parquet(part, index=False)
            parts.append(df)
            log(f'USDM {code}: {df.fips.nunique()} counties, {len(df):,} rows')
        except Exception as e:
            failures.append({'state': code, 'error': str(e)[:200]}); log(f'USDM {code} failed: {e}')
    df = pd.concat(parts, ignore_index=True).sort_values(['fips', 'map_date'])
    write(df, out)
    save_failures(OUT / 'usdm_failures.json', failures)


if __name__ == '__main__':
    main()
