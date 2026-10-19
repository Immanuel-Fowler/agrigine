"""Shared pieces of the national data pipeline: paths, years, polite HTTP, county list, logging.

Every source is public and needs no account or key. Each script writes one table under data/national/<source>/
and can be re-run; finished pieces are skipped so an interrupted pull picks up where it stopped.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parent.parent
NAT = REPO / 'data' / 'national'
FIRST_YEAR, LAST_YEAR = 2000, 2025
YEARS = range(FIRST_YEAR, LAST_YEAR + 1)
# The lower 48 plus DC. Alaska and Hawaii have almost no NASS county yields for these crops.
EXCLUDE_STATES = {'02', '15', '60', '66', '69', '72', '78'}
CROPS = {
    'CORN': 'C', 'SOYBEANS': 'S', 'WHEAT': 'W', 'SORGHUM': 'G', 'COTTON': 'T', 'RICE': 'R',
}
UA = {'User-Agent': 'agrigine-pipeline (open source; https://github.com/ms-cc-org/DSU-Hackathon-2026-Team-JAMS)'}

session = requests.Session()
session.headers.update(UA)


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def get(url, *, params=None, tries=5, timeout=120, **kw):
    """GET with retries and backoff; the public services rate-limit politely rather than ban."""
    for n in range(tries):
        try:
            # Connect fast or fail; never wait more than 90 s for a byte, whatever the caller asked (a hung socket
            # otherwise stalls a thread for the whole timeout, and every pull has a few).
            r = session.get(url, params=params, timeout=(15, min(timeout, 90)), **kw)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f'{r.status_code} from {url[:80]}')
            r.raise_for_status()
            return r
        except (requests.RequestException, OSError) as e:
            if n == tries - 1:
                raise
            time.sleep(2 ** n + 1)
            log(f'retry {n + 1}: {str(e)[:100]}')


def counties() -> pd.DataFrame:
    """Every county in the lower 48 + DC with its centroid, from counties.py; fips is text."""
    p = NAT / 'counties' / 'counties.parquet'
    if not p.exists():
        sys.exit('Run pipeline/counties.py first.')
    return pd.read_parquet(p)


def write(df: pd.DataFrame, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    log(f'wrote {path.relative_to(REPO)}: {len(df):,} rows')


def save_failures(path: Path, failures: list):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(failures, indent=1))
    if failures:
        log(f'{len(failures)} failures listed in {path.relative_to(REPO)}')
