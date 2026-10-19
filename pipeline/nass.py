"""County crop records for every county: yield, planted and harvested acres, production, by crop and year,
with irrigated / non-irrigated splits where NASS publishes them.

Source: USDA NASS QuickStats bulk file (the whole crops survey, ~1.1 GB gzipped, tab-separated), public, no key.
It is streamed and filtered on the fly, so nothing large is kept on disk.
Writes data/national/nass/nass_county.parquet: fips, crop, year, practice, yield_per_acre, acres_planted,
acres_harvested, production, status.
"""
import gzip
import io
import re

import pandas as pd

from common import EXCLUDE_STATES, FIRST_YEAR, LAST_YEAR, NAT, get, log, write

INDEX = 'https://www.nass.usda.gov/datasets/'
OUT = NAT / 'nass'
COMMODITIES = {'CORN', 'SOYBEANS', 'WHEAT', 'SORGHUM', 'COTTON', 'RICE'}
# Which NASS series are the ones we mean by "the crop": grain corn, all soybeans, winter wheat, grain sorghum,
# upland cotton (lint), all rice.
CLASS_OK = {
    ('CORN', 'ALL CLASSES', 'GRAIN'), ('SOYBEANS', 'ALL CLASSES', 'ALL UTILIZATION PRACTICES'),
    ('WHEAT', 'WINTER', 'ALL UTILIZATION PRACTICES'), ('SORGHUM', 'ALL CLASSES', 'GRAIN'),
    ('COTTON', 'UPLAND', 'ALL UTILIZATION PRACTICES'), ('RICE', 'ALL CLASSES', 'ALL UTILIZATION PRACTICES'),
}
PLANTED_OK = {('CORN', 'ALL CLASSES', 'ALL UTILIZATION PRACTICES'), ('SORGHUM', 'ALL CLASSES', 'ALL UTILIZATION PRACTICES')}
STATS = {'YIELD': 'yield_per_acre', 'AREA PLANTED': 'acres_planted', 'AREA HARVESTED': 'acres_harvested', 'PRODUCTION': 'production'}
PRACTICE = {'ALL PRODUCTION PRACTICES': 'all', 'IRRIGATED': 'irrigated', 'NON-IRRIGATED': 'non_irrigated'}
KEEP = ['COMMODITY_DESC', 'CLASS_DESC', 'PRODN_PRACTICE_DESC', 'UTIL_PRACTICE_DESC', 'STATISTICCAT_DESC', 'UNIT_DESC',
        'DOMAIN_DESC', 'AGG_LEVEL_DESC', 'STATE_ANSI', 'COUNTY_ANSI', 'YEAR', 'VALUE']


def latest_file():
    names = sorted(set(re.findall(r'qs\.crops_\d{8}\.txt\.gz', get(INDEX).text)))
    if not names:
        raise RuntimeError('no qs.crops_*.txt.gz on the NASS datasets page')
    return INDEX + names[-1]


def download(url):
    """The 1.1 GB file, fetched in resumable 50 MB ranges so a dropped connection costs one range, not the file."""
    path = NAT / 'raw' / 'nass' / url.rsplit('/', 1)[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    total = int(get(url, stream=True).headers['Content-Length'])
    have = path.stat().st_size if path.exists() else 0
    if have >= total:
        return path
    log(f'downloading {path.name}: {total / 1e6:.0f} MB, {have / 1e6:.0f} MB already')
    with path.open('ab') as f:
        while have < total:
            end = min(have + 50_000_000, total) - 1
            r = get(url, headers={'Range': f'bytes={have}-{end}'}, timeout=600)
            f.write(r.content); have += len(r.content)
            log(f'  {have / 1e6:.0f} / {total / 1e6:.0f} MB')
    return path


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    url = latest_file()
    path = download(url)
    log(f'parsing {path.name}')
    parts = []
    with gzip.open(path, 'rt', encoding='latin-1') as gz, pd.read_csv(gz, sep='\t', usecols=KEEP, dtype=str, chunksize=500_000, quoting=3) as reader:
      for n, chunk in enumerate(reader):
          c = chunk[chunk.AGG_LEVEL_DESC.eq('COUNTY') & chunk.COMMODITY_DESC.isin(COMMODITIES) & chunk.DOMAIN_DESC.eq('TOTAL')
                    & chunk.STATISTICCAT_DESC.isin(STATS) & chunk.PRODN_PRACTICE_DESC.isin(PRACTICE) & chunk.COUNTY_ANSI.notna()]
          c = c[c.YEAR.astype(int).between(FIRST_YEAR, LAST_YEAR) & ~c.STATE_ANSI.isin(EXCLUDE_STATES)]
          # Planted acres for grain corn and grain sorghum are filed under "all utilization practices" (planted for any use).
          c = c[[(a, b, u) in CLASS_OK or (st == 'AREA PLANTED' and (a, b, u) in PLANTED_OK)
                 for a, b, u, st in zip(c.COMMODITY_DESC, c.CLASS_DESC, c.UTIL_PRACTICE_DESC, c.STATISTICCAT_DESC)]]
          if len(c):
              parts.append(c)
          if n % 20 == 0:
              log(f'  chunk {n}: {sum(len(p) for p in parts):,} rows kept')
    raw = pd.concat(parts, ignore_index=True)
    raw['fips'] = raw.STATE_ANSI.str.zfill(2) + raw.COUNTY_ANSI.str.zfill(3)
    raw['crop'] = raw.COMMODITY_DESC.str.lower()
    raw['year'] = raw.YEAR.astype(int)
    raw['practice'] = raw.PRODN_PRACTICE_DESC.map(PRACTICE)
    raw['stat'] = raw.STATISTICCAT_DESC.map(STATS)
    raw['value'] = pd.to_numeric(raw.VALUE.str.replace(',', ''), errors='coerce')   # "(D)" withheld → NaN
    raw['withheld'] = raw.VALUE.str.strip().isin(['(D)', '(Z)', '(NA)'])
    # Cotton yields are lb/acre and production in 480-lb bales; rice yields lb/acre, production cwt. Keep NASS units, note them.
    units = raw.groupby(['crop', 'stat']).UNIT_DESC.first().to_dict()
    tab = raw.pivot_table(index=['fips', 'crop', 'year', 'practice'], columns='stat', values='value', aggfunc='first').reset_index()
    wh = raw[raw.withheld].groupby(['fips', 'crop', 'year', 'practice']).size().rename('withheld').reset_index()
    tab = tab.merge(wh, how='left', on=['fips', 'crop', 'year', 'practice'])
    tab['status'] = tab.apply(lambda r: 'reported' if pd.notna(r.get('yield_per_acre')) else ('suppressed' if r.withheld > 0 else 'not_reported'), axis=1)
    for c in STATS.values():
        if c not in tab:
            tab[c] = pd.NA
    tab = tab[['fips', 'crop', 'year', 'practice', 'yield_per_acre', 'acres_planted', 'acres_harvested', 'production', 'status']].sort_values(['fips', 'crop', 'year', 'practice'])
    write(tab, OUT / 'nass_county.parquet')
    (OUT / 'units.json').write_text(pd.Series({f'{k[0]}.{k[1]}': v for k, v in units.items()}).to_json(indent=1))
    log(f'{tab.fips.nunique():,} counties; reported yields: {tab[tab.practice.eq("all") & tab.status.eq("reported")].groupby("crop").size().to_dict()}')


if __name__ == '__main__':
    main()
