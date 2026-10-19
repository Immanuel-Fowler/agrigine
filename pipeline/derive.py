"""Turns the national pulls into the season table the app and the models use (the hackathon "master" table,
rebuilt for every county and six crops), plus freeze dates and monthly weather.

Definitions follow the hackathon data dictionary so the numbers are comparable:
  season windows fixed per crop; weather summed/averaged over the window; GDD with crop base/cap;
  drought = Drought Monitor weeks whose map date falls in the window (worst level with > 1% of the county, weeks
  in D2+, mean DSCI); yield anomaly = OLS residual over the fitted value across 2000–2025 (NaN under 10 yields).

Writes data/national/season/season.parquet   fips, crop, year, yield, status, acres, production, precip_mm,
                                              precip_anomaly_pct, tavg_c, extreme_heat_days, gdd, max_drought_severity,
                                              weeks_in_d2_plus, mean_dsci, hot_nights, flowering_heat_days,
                                              longest_dry_spell_days, heavy_rain_days, yield_anomaly_pct
       data/national/season/freeze.parquet   fips, year, last_spring_freeze_doy, first_fall_freeze_doy, spring_rain_mm
       data/national/season/monthly.parquet  fips, year, month, rain_mm, tmax_mean_c
"""
import numpy as np
import pandas as pd

from common import NAT, YEARS, counties, log, write

OUT = NAT / 'season'
# start (month, day), end (month, day), starts the year before harvest, GDD base, GDD cap, flowering month
WINDOWS = {
    'corn': ((5, 1), (9, 30), False, 10, 30, 7),
    'soybeans': ((5, 1), (10, 31), False, 10, 30, 8),
    'wheat': ((9, 1), (6, 30), True, 0, 26, 5),
    'sorghum': ((6, 1), (10, 31), False, 10, 38, 8),
    'cotton': ((4, 15), (10, 31), False, 15.6, 35, 7),     # upland cotton: USDA usual dates; GDD base 60 °F
    'rice': ((4, 1), (9, 30), False, 10, 35, 7),
}
DATES = pd.date_range('1999-09-01', '2025-12-31')
DI = {d: i for i, d in enumerate(DATES)}


def load_daily(order):
    """[day][county] float32 arrays of tmax, tmin and rain for 1999-09-01..2025-12-31 (the 1999 tail feeds wheat 2000)."""
    arrs = {c: np.full((len(DATES), len(order)), np.nan, np.float32) for c in ('tmax_c', 'tmin_c', 'pcpn_mm')}
    col = {f: j for j, f in enumerate(order)}
    for y in list(YEARS):
        p = NAT / 'weather' / f'daily_{y}.parquet'
        if not p.exists():
            log(f'  no weather for {y}'); continue
        df = pd.read_parquet(p)
        r = df.date.map(DI).to_numpy(); c = df.fips.map(col).to_numpy()
        ok = np.isfinite(r) & np.isfinite(c)
        for k in arrs:
            arrs[k][r[ok].astype(int), c[ok].astype(int)] = df[k].to_numpy()[ok]
    return arrs


def season_weather(arrs, order):
    rows = []
    tmax, tmin, rain = arrs['tmax_c'], arrs['tmin_c'], arrs['pcpn_mm']
    for crop, ((sm, sd), (em, ed), before, base, cap, fm) in WINDOWS.items():
        gdd_day = np.clip((np.minimum(tmax, cap) + np.maximum(tmin, base)) / 2 - base, 0, None)
        for y in YEARS:
            a, b = DI[pd.Timestamp(y - 1 if before else y, sm, sd)], DI[pd.Timestamp(y, em, ed)] + 1
            tx, tn, pr, gd = tmax[a:b], tmin[a:b], rain[a:b], gdd_day[a:b]
            fl = DATES[a:b].month == fm
            dry = pr < 1
            # longest run of dry days: cumulative count reset at wet days
            run = np.zeros(len(order), np.int32); best = np.zeros(len(order), np.int32)
            for d in dry:
                run = np.where(d, run + 1, 0); best = np.maximum(best, run)
            rows.append(pd.DataFrame({
                'fips': order, 'crop': crop, 'year': y,
                'precip_mm': np.nansum(pr, 0), 'tavg_c': np.nanmean((tx + tn) / 2, 0),
                'extreme_heat_days': np.nansum(tx >= 35, 0), 'gdd': np.nansum(gd, 0),
                'hot_nights': np.nansum(tn >= 22, 0), 'flowering_heat_days': np.nansum(tx[fl] >= 32, 0),
                'longest_dry_spell_days': best, 'heavy_rain_days': np.nansum(pr >= 25, 0),
                'days_missing': np.isnan(tx).sum(0),
            }))
    sw = pd.concat(rows, ignore_index=True)
    bad = sw.days_missing > 10
    sw.loc[bad, ['precip_mm', 'tavg_c', 'extreme_heat_days', 'gdd']] = np.nan
    m = sw.groupby(['fips', 'crop']).precip_mm.transform('mean')
    sw['precip_anomaly_pct'] = (sw.precip_mm - m) / m * 100
    return sw.drop(columns='days_missing')


def season_drought():
    dr = pd.read_parquet(NAT / 'drought' / 'drought_weekly.parquet')
    worst = np.zeros(len(dr), np.int8)
    for k in range(5):
        worst = np.where(dr[[f'D{j}' for j in range(k, 5)]].sum(axis=1) > 1, k + 1, worst)
    dr['worst'] = worst; dr['d2'] = (dr[['D2', 'D3', 'D4']].sum(axis=1) > 1)
    md = dr.map_date.dt.month * 100 + dr.map_date.dt.day
    rows = []
    for crop, ((sm, sd), (em, ed), before, *_) in WINDOWS.items():
        s, e = sm * 100 + sd, em * 100 + ed
        if before:
            inside = (md >= s) | (md <= e); season = dr.map_date.dt.year + (md >= s).astype(int)
        else:
            inside = (md >= s) & (md <= e); season = dr.map_date.dt.year
        sub = dr[inside].assign(year=season[inside])
        g = sub.groupby(['fips', 'year'])
        t = pd.DataFrame({'max_drought_severity': g.worst.max(), 'weeks_in_d2_plus': g.d2.sum(), 'mean_dsci': g.dsci.mean()}).reset_index()
        t.insert(1, 'crop', crop); rows.append(t[t.year.isin(YEARS)])
    return pd.concat(rows, ignore_index=True)


def yields():
    p = NAT / 'nass' / 'nass_county.parquet'
    if not p.exists():
        log('  no NASS table yet: yields left empty'); return None
    n = pd.read_parquet(p)
    n = n[n.practice.eq('all')].drop(columns='practice')
    # Anomaly vs the county's own 2000–2025 trend (OLS), only with 10+ reported yields.
    out = []
    for (f, c), g in n.groupby(['fips', 'crop']):
        g = g.copy(); y = g.yield_per_acre.to_numpy(float); x = g.year.to_numpy(float); ok = np.isfinite(y)
        if ok.sum() >= 10:
            b, a = np.polyfit(x[ok], y[ok], 1); fit = a + b * x
            g['yield_anomaly_pct'] = np.where(ok & (fit > 0), (y - fit) / fit * 100, np.nan)
        else:
            g['yield_anomaly_pct'] = np.nan
        out.append(g)
    return pd.concat(out, ignore_index=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    order = counties().fips.tolist()
    log('loading daily weather'); arrs = load_daily(order)
    log('season weather'); sw = season_weather(arrs, order)
    log('season drought'); sd = season_drought()
    season = sw.merge(sd, on=['fips', 'crop', 'year'], how='left')
    ny = yields()
    if ny is not None:
        season = season.merge(ny, on=['fips', 'crop', 'year'], how='left')
        season['status'] = season.status.fillna('-')
        # Keep only county × crop pairs that NASS has ever reported for; weather alone is not a crop record.
        grown = ny.groupby(['fips', 'crop']).yield_per_acre.apply(lambda s: s.notna().any())
        season = season[season.set_index(['fips', 'crop']).index.map(grown).fillna(False).to_numpy()]
    write(season.sort_values(['fips', 'crop', 'year']).reset_index(drop=True), OUT / 'season.parquet')

    log('freeze dates and monthly weather')
    tmin, tmax, rain = arrs['tmin_c'], arrs['tmax_c'], arrs['pcpn_mm']
    fz, mo = [], []
    for y in YEARS:
        a, b = DI[pd.Timestamp(y, 1, 1)], DI[pd.Timestamp(y, 12, 31)] + 1
        doy = np.arange(1, b - a + 1)[:, None]; month = DATES[a:b].month.to_numpy()[:, None]
        frost = tmin[a:b] <= 0
        spring = np.where((frost & (month <= 7)).any(0), np.max(np.where(frost & (month <= 7), doy, 0), 0), np.nan)
        fall = np.where((frost & (month >= 8)).any(0), np.min(np.where(frost & (month >= 8), doy, 999), 0), np.nan)
        sr = np.nansum(np.where((month >= 4) & (month <= 5), rain[a:b], 0), 0)
        fz.append(pd.DataFrame({'fips': order, 'year': y, 'last_spring_freeze_doy': spring, 'first_fall_freeze_doy': fall, 'spring_rain_mm': sr}))
        for m in range(1, 13):
            sel = (month[:, 0] == m)
            mo.append(pd.DataFrame({'fips': order, 'year': y, 'month': m, 'rain_mm': np.nansum(rain[a:b][sel], 0), 'tmax_mean_c': np.nanmean(tmax[a:b][sel], 0)}))
    write(pd.concat(fz, ignore_index=True), OUT / 'freeze.parquet')
    write(pd.concat(mo, ignore_index=True), OUT / 'monthly.parquet')


if __name__ == '__main__':
    main()
