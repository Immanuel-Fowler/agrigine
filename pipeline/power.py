"""Daily soil moisture, air dryness, crop water demand, sunlight, wind and humidity for every county, 2000–2025.

Source: NASA POWER (MERRA-2 reanalysis, ~0.5°), point API at each county centroid, no key. One request per
county for the whole period; responses are cached in data/national/raw/power/<fips>.csv so re-runs only fetch
what is missing. ET0 is FAO-56 Penman-Monteith computed from POWER's temperature, humidity, wind and sunlight.
Writes data/national/power/daily_<year>.parquet: fips, date, vpd_kpa, et0_mm, srad_wm2, wind_ms, rh_pct, soil_wetness_pct.
"""
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from common import NAT, counties, get, log, save_failures, write

RAW = NAT / 'raw' / 'power'
OUT = NAT / 'power'
PARAMS = 'T2M,T2M_MAX,T2M_MIN,RH2M,WS2M,ALLSKY_SFC_SW_DWN,GWETROOT'
URL = 'https://power.larc.nasa.gov/api/temporal/daily/point?parameters={p}&community=AG&longitude={lon}&latitude={lat}&start=19991101&end=20251231&format=CSV'


def fetch(fips, lon, lat):
    path = RAW / f'{fips}.csv'
    if path.exists() and path.stat().st_size > 10000:
        return None
    try:
        path.write_bytes(get(URL.format(p=PARAMS, lon=lon, lat=lat), timeout=180).content)
        return None
    except Exception as e:
        return {'fips': fips, 'error': str(e)[:200]}


def sat_vp(t):
    """Saturation vapor pressure, kPa, at temperature t in C (FAO-56 eq. 11)."""
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def et0_fao56(tmax, tmin, rh, u2, rs, lat_deg, doy, elev):
    """Daily FAO-56 Penman-Monteith reference evapotranspiration, mm/day."""
    tmean = (tmax + tmin) / 2
    es = (sat_vp(tmax) + sat_vp(tmin)) / 2
    ea = rh / 100 * es
    delta = 4098 * sat_vp(tmean) / (tmean + 237.3) ** 2
    gamma = 0.000665 * 101.3 * ((293 - 0.0065 * elev) / 293) ** 5.26
    phi = np.radians(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    dec = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    ra = 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))
    rso = (0.75 + 2e-5 * elev) * ra
    rnl = 4.903e-9 * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2 * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * np.clip(rs / rso, 0, 1) - 0.35)
    rn = 0.77 * rs - rnl
    return np.maximum(0, (0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)) / (delta + gamma * (1 + 0.34 * u2)))


def parse(path, fips, lat):
    text = path.read_text()
    head, _, body = text.partition("-END HEADER-")
    elev = float(m.group(1)) if (m := re.search(r"=\s*([-\d.]+)\s*meters", head)) else 300.0
    df = pd.read_csv(io.StringIO(body.strip())).replace(-999, np.nan)
    date = pd.to_datetime(df.YEAR.astype(str), format="%Y") + pd.to_timedelta(df.DOY - 1, unit="D")
    es = (sat_vp(df.T2M_MAX) + sat_vp(df.T2M_MIN)) / 2
    return pd.DataFrame({
        "fips": fips, "date": date,
        "vpd_kpa": (es - df.RH2M / 100 * es).round(2),
        "et0_mm": et0_fao56(df.T2M_MAX, df.T2M_MIN, df.RH2M, df.WS2M, df.ALLSKY_SFC_SW_DWN, lat, df.DOY, elev).round(1),
        "srad_wm2": (df.ALLSKY_SFC_SW_DWN * 11.574).round(0),
        "wind_ms": df.WS2M.round(1),
        "rh_pct": df.RH2M.round(0),
        "soil_wetness_pct": (df.GWETROOT * 100).round(0),
    })



def main():
    RAW.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    c = counties()
    centers = list(zip(c.fips, c.lon, c.lat))
    log(f'POWER: {len(centers):,} counties, {sum(1 for f, *_ in centers if (RAW / f"{f}.csv").exists())} cached')
    t0 = time.time(); done = 0; failures = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(lambda x: fetch(*x), centers):
            done += 1
            if r: failures.append(r)
            if done % 200 == 0: log(f'  {done:,}/{len(centers):,} in {time.time() - t0:.0f} s, {len(failures)} failed')
    save_failures(OUT / 'power_failures.json', failures)
    ok = [(f, lat) for f, _, lat in centers if (RAW / f'{f}.csv').exists() and (RAW / f'{f}.csv').stat().st_size > 10000]
    log(f'parsing {len(ok):,} counties')
    daily = pd.concat([parse(RAW / f'{f}.csv', f, lat) for f, lat in ok], ignore_index=True)
    for year, part in daily.groupby(daily.date.dt.year):
        if year >= 2000:
            write(part.reset_index(drop=True), OUT / f'daily_{year}.parquet')


if __name__ == '__main__':
    main()
