"""Satellite greenness for every county: NDVI and EVI per 16-day composite, then per year (mean, peak, peak day).

Source: NASA MODIS MOD13Q1 (Terra, 250 m, 16-day) through the ORNL DAAC subsets API, which needs no account.
It samples a 9 × 9 km box around each county's centroid (the API's reach), so this is "greenness near the county's
centre", not a full-county mean. Responses are cached per county and composite batch, so the pull can be stopped
and resumed; the whole country is ~200k small requests and takes many hours.
Writes data/national/modis/modis_16day.parquet (fips, date, ndvi, evi) and modis_county.parquet (fips, year, ndvi_mean,
ndvi_max, evi_mean, evi_max, peak_ndvi_doy).
"""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from common import FIRST_YEAR, LAST_YEAR, NAT, counties, get, log, save_failures, write

API = 'https://modis.ornl.gov/rst/api/v1/MOD13Q1'
RAW = NAT / 'raw' / 'modis'
OUT = NAT / 'modis'
BANDS = {'ndvi': '250m_16_days_NDVI', 'evi': '250m_16_days_EVI', 'qa': '250m_16_days_pixel_reliability'}
KM = 4            # 4 km each side of the centroid: a 33 × 33 pixel sample
PER_CALL = 10     # the API's limit on composites per request


def dates():
    d = get(f'{API}/dates', params={'latitude': 41.68, 'longitude': -93.57}).json()['dates']
    return [x['modis_date'] for x in d if FIRST_YEAR <= int(x['modis_date'][1:5]) <= LAST_YEAR]


def county(fips, lon, lat, batches):
    path = RAW / f'{fips}.json'
    done = json.loads(path.read_text()) if path.exists() else {}
    changed = False
    for b in batches:
        key = f'{b[0]}_{b[-1]}'
        if key in done:
            continue
        rec = {}
        try:
            for name, band in BANDS.items():
                r = get(f'{API}/subset', params={'latitude': lat, 'longitude': lon, 'band': band, 'startDate': b[0], 'endDate': b[-1], 'kmAboveBelow': KM, 'kmLeftRight': KM}, timeout=120).json()
                rec[name] = [(s['modis_date'], s['data']) for s in r['subset']]
            done[key] = rec; changed = True
            path.write_text(json.dumps(done))
            if PROGRESS: PROGRESS.tick()
        except Exception as e:
            return {'fips': fips, 'batch': key, 'error': str(e)[:160]}
        time.sleep(0.2)
    if changed:
        path.write_text(json.dumps(done))
    return None


class Progress:
    """One line in the terminal: a bar, batches done of total, the rate and the time left. Resumed batches count as done."""
    def __init__(self, total, already):
        self.total, self.done, self.start_done = total, already, already
        self.t0, self.last, self.lock = time.time(), 0.0, threading.Lock()

    def tick(self, n=1, force=False):
        with self.lock:
            self.done += n
            now = time.time()
            if not force and now - self.last < 1:
                return
            self.last = now
            fresh = self.done - self.start_done; el = now - self.t0
            rate = fresh / el * 3600 if el > 0 and fresh else 0.0
            left = (self.total - self.done) / (rate / 3600) if rate else float('nan')
            eta = '—' if left != left else (f'{left / 86400:.1f} d' if left > 86400 else f'{left / 3600:.1f} h' if left > 3600 else f'{left / 60:.0f} min')
            frac = self.done / self.total; bar = '#' * int(frac * 40) + '.' * (40 - int(frac * 40))
            sys.stdout.write(f'\r[{bar}] {self.done:,}/{self.total:,} batches  {frac:6.1%}  {rate:,.0f}/h  ETA {eta}   ')
            sys.stdout.flush()


PROGRESS = None


def summarize(fips):
    path = RAW / f'{fips}.json'
    if not path.exists():
        return None
    rows = []
    for rec in json.loads(path.read_text()).values():
        qa = {d: np.array(v, float) for d, v in rec.get('qa', [])}
        for (d, nd), (_, ev) in zip(rec['ndvi'], rec['evi']):
            nd, ev = np.array(nd, float) * 1e-4, np.array(ev, float) * 1e-4
            good = (qa[d] <= 1) if d in qa else np.ones(len(nd), bool)     # 0 good, 1 marginal; 2 snow, 3 cloud
            good &= (nd > -0.3) & (nd < 1)
            if good.sum() < 10:
                continue
            rows.append({'fips': fips, 'date': pd.Timestamp(int(d[1:5]), 1, 1) + pd.Timedelta(days=int(d[5:]) - 1), 'ndvi': float(nd[good].mean()), 'evi': float(ev[good].mean())})
    return rows


def main():
    RAW.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    c = counties()
    ds = dates()
    batches = [ds[i:i + PER_CALL] for i in range(0, len(ds), PER_CALL)]
    workers = int(sys.argv[sys.argv.index('--workers') + 1]) if '--workers' in sys.argv else 4
    global PROGRESS
    already = sum(len(json.loads(p.read_text())) for p in RAW.glob('*.json'))
    total = len(c) * len(batches)
    log(f'MODIS: {len(c):,} counties × {len(batches)} batches × {len(BANDS)} bands = {total:,} batches; {already:,} already pulled; {workers} workers. Ctrl-C stops; rerun resumes.')
    PROGRESS = Progress(total, already)
    PROGRESS.tick(0, force=True)
    failures = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for r in pool.map(lambda x: county(x[0], x[1], x[2], batches), zip(c.fips, c.lon, c.lat)):
            if r: failures.append(r)
    PROGRESS.tick(0, force=True); print()
    log(f'pull finished: {len(failures)} incomplete counties (listed in modis_failures.json; rerun to retry)')
    save_failures(OUT / 'modis_failures.json', failures)
    rows = [r for f in c.fips for r in (summarize(f) or [])]
    d16 = pd.DataFrame(rows).sort_values(['fips', 'date'])
    write(d16, OUT / 'modis_16day.parquet')
    d16['year'] = d16.date.dt.year
    g = d16.groupby(['fips', 'year'])
    yr = g.agg(ndvi_mean=('ndvi', 'mean'), ndvi_max=('ndvi', 'max'), evi_mean=('evi', 'mean'), evi_max=('evi', 'max')).reset_index()
    peak = d16.loc[g.ndvi.idxmax()][['fips', 'year', 'date']].assign(peak_ndvi_doy=lambda d: d.date.dt.dayofyear)[['fips', 'year', 'peak_ndvi_doy']]
    write(yr.merge(peak, on=['fips', 'year']).round(4), OUT / 'modis_county.parquet')


if __name__ == '__main__':
    main()
