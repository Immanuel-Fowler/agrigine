"""Writes the files the Agrigine app loads, for every county, from data/national/. Replaces agrigine/public/data.

One bundle cannot hold 3,100 counties, so the data is split by what a screen needs at once:

  index.json                 every county (fips, name, state, centroid, soil, NCCPI, crops), cities, years,
                             drought week layout, daily channel layout, state list
  geo.json                   simplified outer rings for every county ([fips, rings] pairs)
  season/common.bin          int16 [field][county][year]: greenness, freeze dates, spring rain, monthly rain and highs
  season/<crop>.bin          int16 [field][county][year]: yield, anomaly, acres, production, season weather and drought,
                             derived season weather, irrigation, insurance payouts by cause group, storm counts and
                             damage by season; plus <crop>.status (one letter per county-year)
  drought/<year>.bin         int16 [2][county][week]: worst Drought Monitor level (0-5) and DSCI for the maps in that year
                             (2026–2028 with --with-predictions: Delta Gamma's predicted maps)
  storms/<year>.json         {fips: [[day since 2000-01-01, type, magnitude, crop damage USD], ...]} for that year
  county/<fips>.json         one county's detail: every storm event, insurance payouts by cause and by month
  daily/<year>/<ch>.bin      int16 [county][day of year], one channel; the dial's year and layer load one file
                             (2026–2028 with --with-predictions: storage channels faded from Dec 31, 2025, the rest the normal)
  daily/normals.bin          int16 [channel][county][slot 0-365]: rain30, tmax, vpd, wb30, soil (2000-2025 means)
  county/<fips>.daily.bin    int16 [channel][day 2000-01-01..2025-12-31]: all channels for one county (profiles)

  predict/index.json         the model cards and the serving table (with --with-predictions)
  predict/<year>/<ch>.bin    int16 [county][day of year]: one day-by-day prediction channel (drought chance, yield nowcast, loss chance)
  predict/static.bin         int16 [channel][county][slot 0-365]: calendar channels (frost risk by date)

Scales and field orders are written into index.json so the app never hard-codes them.
Run after pipeline/derive.py: python3 pipeline/build_app.py [--with-predictions]

With --with-predictions the season files carry three more years (2026–2028, status letter p) from the models in
models/ (models/common/outputs.py): yields on trend with their range, planted acres and production, season temperature
on its warming trend, rain as a distribution, freeze dates and the safe planting date; everything no model claims is the
county's typical season. Daily, drought and storm files stay 2000–2025.
"""
import json
import shutil
import sys

import numpy as np
import pandas as pd

from common import NAT, REPO, YEARS, counties, log

APP = REPO / 'agrigine' / 'public' / 'data'
WITH_PREDICTIONS = '--with-predictions' in sys.argv
if WITH_PREDICTIONS:
    sys.path.insert(0, str(REPO))
    from models.common import outputs as O
    OUT_YEARS = list(YEARS) + O.FUTURE_YEARS
else:
    OUT_YEARS = list(YEARS)
CROPS = {'corn': 'C', 'soybeans': 'S', 'wheat': 'W', 'sorghum': 'G', 'cotton': 'T', 'rice': 'R'}
CROP_INDEX = {k: j for j, k in enumerate(CROPS.values())}
STATUS = {'reported': 'r', 'not_reported': 'n', 'suppressed': 's', 'predicted': 'p'}
MISSING = -32768
NY = len(OUT_YEARS)
LOSS_GROUPS = ['drought', 'heat', 'wet', 'hail', 'wind', 'freeze', 'price', 'other']
STORM_TYPE = {'Hail': 0, 'Thunderstorm Wind': 1, 'High Wind': 1, 'Strong Wind': 1, 'Tornado': 2, 'Flash Flood': 3, 'Flood': 3}
# Crop season windows (lib/storms.ts WINDOWS): start month, day, end month, day, starts the year before harvest
WINDOWS = {'C': (5, 1, 9, 30, False), 'S': (5, 1, 10, 31, False), 'G': (6, 1, 10, 31, False), 'W': (9, 1, 6, 30, True),
           'T': (4, 15, 10, 31, False), 'R': (4, 1, 9, 30, False)}
DAY0 = pd.Timestamp('2000-01-01')
DATES = pd.date_range('2000-01-01', '2025-12-31')
# Daily channels and scales (lib/daily.ts CH / SCALE)
CHANNELS = ['tmax', 'tmin', 'pcpn', 'rain7', 'rain30', 'dry', 'vpd', 'et0', 'srad', 'wind', 'rh', 'wb30', 'soil']
SCALE = [10, 10, 10, 10, 1, 1, 100, 10, 1, 10, 1, 1, 1]
POWER = {'vpd': 'vpd_kpa', 'et0': 'et0_mm', 'srad': 'srad_wm2', 'wind': 'wind_ms', 'rh': 'rh_pct', 'soil': 'soil_wetness_pct'}

# Season fields per crop: (name, source column, scale). Values are stored as round(value × scale) in int16.
CROP_FIELDS = [
    ('y', 'yield_per_acre', 10), ('a', 'yield_anomaly_pct', 10), ('ap', 'acres_planted', 0.01), ('ah', 'acres_harvested', 0.01),
    ('pd', 'production', 1e-5),                               # production in 100k units (bu, bales, cwt)
    ('pr', 'precip_mm', 1), ('pa', 'precip_anomaly_pct', 10), ('tv', 'tavg_c', 10), ('ht', 'extreme_heat_days', 1),
    ('gd', 'gdd', 1), ('sv', 'max_drought_severity', 1), ('wk', 'weeks_in_d2_plus', 1), ('ds', 'mean_dsci', 1),
    ('hn', 'hot_nights', 1), ('fh', 'flowering_heat_days', 1), ('dry', 'longest_dry_spell_days', 1), ('hr', 'heavy_rain_days', 1),
    ('sh', 'irrigated_share', 1000), ('yi', 'yield_irrigated', 10), ('yn', 'yield_non_irrigated', 10),
    # predicted seasons only: the yield range (% of the expected yield) and the rain range (mm)
    ('yl', 'yield_q10_pct', 10), ('yh', 'yield_q90_pct', 10), ('rl', 'precip_p10_mm', 1), ('rh', 'precip_p90_mm', 1), ('pl', 'production_q10', 1e-5), ('ph', 'production_q90', 1e-5),
] + [(f'i{g}', f'ins_{g}', 1e-3) for g in range(8)] \
  + [('s0', 'storm_0', 1), ('s1', 'storm_1', 1), ('s2', 'storm_2', 1), ('s3', 'storm_3', 1), ('s4', 'storm_4', 1), ('sd', 'storm_damage', 1e-3)]
COMMON_FIELDS = [('nm', 'ndvi_mean', 1000), ('nx', 'ndvi_max', 1000), ('em', 'evi_mean', 1000), ('na', 'ndvi_anomaly_pct', 10), ('pk', 'peak_ndvi_doy', 1),
                 ('ls', 'last_spring_freeze_doy', 1), ('ff', 'first_fall_freeze_doy', 1), ('sr', 'spring_rain_mm', 1),
                 ('sp', 'safe_planting_doy', 1), ('fd', 'frost_free_days', 1)] \
  + [(f'mp{m}', f'rain_m{m}', 1) for m in range(1, 13)] + [(f'mx{m}', f'tmax_m{m}', 10) for m in range(1, 13)]


def pack(values, scale):
    v = np.asarray(values, float) * scale
    return np.where(np.isfinite(v), np.clip(np.round(v), -32767, 32767), MISSING).astype('<i2')


def grid(df, col, order, scale):
    """[county][year] int16 from a long table with fips, year."""
    piv = df.pivot_table(index='fips', columns='year', values=col, aggfunc='first').reindex(index=order, columns=OUT_YEARS)
    return pack(piv.to_numpy(), scale)


def season_days(k, year):
    sm, sd, em, ed, before = WINDOWS[k]
    return (pd.Timestamp(year - 1 if before else year, sm, sd) - DAY0).days, (pd.Timestamp(year, em, ed) - DAY0).days


def main():
    c = counties(); order = c.fips.tolist(); pos = {f: j for j, f in enumerate(order)}
    if APP.exists():
        shutil.rmtree(APP)
    for d in ('season', 'drought', 'storms', 'county', 'daily'):
        (APP / d).mkdir(parents=True)

    # ---------- season tables ----------
    log('season files')
    season = pd.read_parquet(NAT / 'season' / 'season.parquet')
    nass = pd.read_parquet(NAT / 'nass' / 'nass_county.parquet')
    irr = nass[nass.practice.ne('all')].pivot_table(index=['fips', 'crop', 'year'], columns='practice', values=['yield_per_acre', 'acres_harvested']).reset_index()
    irr.columns = ['fips', 'crop', 'year', 'ah_irr', 'ah_non', 'y_irr', 'y_non']
    tot = nass[nass.practice.eq('all')][['fips', 'crop', 'year', 'acres_harvested']]
    irr = irr.merge(tot, on=['fips', 'crop', 'year'], how='left')
    irr['irrigated_share'] = (irr.ah_irr / irr.acres_harvested).clip(0, 1)
    irr = irr.rename(columns={'y_irr': 'yield_irrigated', 'y_non': 'yield_non_irrigated'})[['fips', 'crop', 'year', 'irrigated_share', 'yield_irrigated', 'yield_non_irrigated']]
    ins = pd.read_parquet(NAT / 'insurance' / 'cause_of_loss.parquet')
    ins = ins[ins.year.isin(YEARS)]
    ins['g'] = ins.cause_group.map({g: i for i, g in enumerate(LOSS_GROUPS)}).fillna(7).astype(int)
    ins_season = ins.groupby(['fips', 'crop', 'year', 'g']).indemnity_usd.sum().unstack('g').reindex(columns=range(8)).fillna(0)
    ins_season.columns = [f'ins_{g}' for g in range(8)]; ins_season = ins_season.reset_index()
    storms = pd.read_parquet(NAT / 'storms' / 'storm_events.parquet')
    storms['day'] = (pd.to_datetime(storms.date) - DAY0).dt.days
    storms = storms[(storms.day >= 0) & (storms.day < len(DATES))].copy()
    storms['t'] = storms.type.map(STORM_TYPE).fillna(4).astype(int)
    storms['dmg'] = storms.crop_damage_usd.fillna(0)
    crops_of = {}
    future = O.future_crop_rows(season) if WITH_PREDICTIONS else None
    for crop, k in CROPS.items():
        s = season[season.crop.eq(crop)].merge(irr[irr.crop.eq(crop)], on=['fips', 'crop', 'year'], how='left') \
                                        .merge(ins_season[ins_season.crop.eq(crop)], on=['fips', 'crop', 'year'], how='left')
        for col in ['yield_q10_pct', 'yield_q90_pct', 'precip_p10_mm', 'precip_p90_mm', 'production_q10', 'production_q90']:
            s[col] = np.nan
        # Storm counts and crop damage per crop season
        rows = []
        for y in YEARS:
            a, b = season_days(k, y)
            ev = storms[(storms.day >= a) & (storms.day <= b)]
            g = ev.groupby('fips')
            r = pd.DataFrame({f'storm_{t}': g.t.apply(lambda s, t=t: int((s == t).sum())) for t in range(5)})
            r['storm_damage'] = g.dmg.sum(); r['year'] = y
            rows.append(r.reset_index())
        s = s.merge(pd.concat(rows), on=['fips', 'year'], how='left')
        for col in [f'storm_{t}' for t in range(5)] + ['storm_damage'] + [f'ins_{g}' for g in range(8)]:
            s[col] = s[col].fillna(0)
        grown = s.groupby('fips').yield_per_acre.apply(lambda v: v.notna().any())
        if WITH_PREDICTIONS:
            # The model rows, plus what no model claims: typical payouts and storms (2000–2025 means), the last irrigation values.
            f = future[future.crop.eq(crop)].copy()
            typical = [f'storm_{t}' for t in range(5)] + ['storm_damage'] + [f'ins_{g}' for g in range(8)]
            # The means fill only what no model provided (Zeta Beta's expected payouts come with the future rows).
            means = s.groupby('fips')[typical].mean().reset_index()
            f = f.merge(means, on='fips', how='left', suffixes=('', '_mean'))
            for col in typical:
                if f'{col}_mean' in f:
                    f[col] = f[col].fillna(f[f'{col}_mean']); f = f.drop(columns=[f'{col}_mean'])
            last = s.sort_values('year').groupby('fips')[['irrigated_share', 'yield_irrigated', 'yield_non_irrigated']].last().reset_index()
            f = f.merge(last, on='fips', how='left', suffixes=('', '_last'))
            for col in ('irrigated_share', 'yield_irrigated', 'yield_non_irrigated'):
                if f'{col}_last' in f:
                    f[col] = f[col].fillna(f[f'{col}_last']); f = f.drop(columns=[f'{col}_last'])
            s = pd.concat([s, f], ignore_index=True)
        arr = np.stack([grid(s, col, order, sc) for _, col, sc in CROP_FIELDS])
        arr.tofile(APP / 'season' / f'{k}.bin')
        st = s.pivot_table(index='fips', columns='year', values='status', aggfunc='first').reindex(index=order, columns=OUT_YEARS).fillna('-')
        letters = st.apply(lambda r: ''.join(STATUS.get(v, '-') for v in r), axis=1)
        (APP / 'season' / f'{k}.status').write_text(''.join(letters))
        for f in grown[grown].index:
            crops_of.setdefault(f, []).append(k)
        log(f'  {crop}: {int(grown.sum()):,} counties, {arr.nbytes / 1e6:.1f} MB')

    # county-wide season fields
    common = pd.read_parquet(NAT / 'season' / 'freeze.parquet')
    mo = pd.read_parquet(NAT / 'season' / 'monthly.parquet')
    for m in range(1, 13):
        mm = mo[mo.month.eq(m)]
        common = common.merge(mm[['fips', 'year', 'rain_mm']].rename(columns={'rain_mm': f'rain_m{m}'}), on=['fips', 'year'], how='left')
        common = common.merge(mm[['fips', 'year', 'tmax_mean_c']].rename(columns={'tmax_mean_c': f'tmax_m{m}'}), on=['fips', 'year'], how='left')
    modis_p = NAT / 'modis' / 'modis_county.parquet'
    if modis_p.exists():
        md = pd.read_parquet(modis_p)
        mean = md.groupby('fips').ndvi_mean.transform('mean')
        md['ndvi_anomaly_pct'] = (md.ndvi_mean - mean) / mean * 100
        common = common.merge(md, on=['fips', 'year'], how='left')
    else:
        log('  no MODIS table yet: greenness left empty')
        for _, col, _ in COMMON_FIELDS[:5]:
            common[col] = np.nan
    common['safe_planting_doy'] = np.nan; common['frost_free_days'] = np.nan
    if WITH_PREDICTIONS:
        common = pd.concat([common, O.future_common_rows()], ignore_index=True)
    np.stack([grid(common, col, order, sc) for _, col, sc in COMMON_FIELDS]).tofile(APP / 'season' / 'common.bin')

    # ---------- weekly drought, per year ----------
    log('drought files')
    dr = pd.read_parquet(NAT / 'drought' / 'drought_weekly.parquet').sort_values(['fips', 'map_date'])
    weeks = sorted(dr.map_date.unique())
    worst = np.zeros(len(dr), np.int16)
    for k in range(5):
        worst = np.where(dr[[f'D{j}' for j in range(k, 5)]].sum(axis=1) > 1, k + 1, worst)
    dr['worst'] = worst; dr['w'] = dr.map_date.map({d: i for i, d in enumerate(weeks)})
    week_years = {}
    for y, g in dr.groupby(dr.map_date.dt.year):
        ws = sorted(g.w.unique()); week_years[int(y)] = [int(ws[0]), len(ws)]
        cat = g.pivot_table(index='fips', columns='w', values='worst', aggfunc='first').reindex(index=order, columns=ws)
        ds = g.pivot_table(index='fips', columns='w', values='dsci', aggfunc='first').reindex(index=order, columns=ws)
        np.stack([pack(cat.to_numpy(), 1), pack(ds.to_numpy(), 1)]).tofile(APP / 'drought' / f'{y}.bin')
    future_drought = O.drought_future() if WITH_PREDICTIONS else None
    if future_drought:
        # 2026–2028 maps from Delta Gamma, appended to the week list so the app reads them like any year.
        base = len(weeks); fw = pd.to_datetime(future_drought['weeks'])
        for y in sorted(set(fw.year)):
            m = np.asarray(fw.year == y); idx = np.where(m)[0]
            week_years[int(y)] = [base + int(idx[0]), int(m.sum())]
            np.stack([pack(future_drought['level'][m].T, 1), pack(future_drought['dsci'][m].T, 1)]).tofile(APP / 'drought' / f'{y}.bin')
        weeks = list(weeks) + list(fw)
        log(f'  drought/<year>.bin for {sorted(set(fw.year))}: {len(fw)} predicted maps')

    # ---------- storms per year, county detail ----------
    log('storm and county files')
    ev_year = storms.assign(y=(DAY0 + pd.to_timedelta(storms.day, 'D')).dt.year)
    for y, g in ev_year.groupby('y'):
        out = {f: [[int(e.day), int(e.t), None if pd.isna(e.magnitude) else round(float(e.magnitude), 2), int(e.dmg)] for e in gg.itertuples()] for f, gg in g.groupby('fips')}
        (APP / 'storms' / f'{y}.json').write_text(json.dumps(out, separators=(',', ':')))
    B62 = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
    dr['code'] = dr.worst.astype(str) + dr.dsci.clip(0, 500).map(lambda v: B62[int(round(v / 500 * 61))])
    wkc = dr.groupby('fips').code.apply(''.join)
    ins['ci'] = ins.crop.map(CROPS).map(CROP_INDEX)
    ins_by = {f: g for f, g in ins.groupby('fips')}
    ev_by = {f: g for f, g in storms.groupby('fips')}
    for f in order:
        rec = {'f': f, 'wkc': wkc.get(f)}
        if f in ev_by:
            rec['ev'] = [[int(e.day), int(e.t), None if pd.isna(e.magnitude) else round(float(e.magnitude), 2), int(e.dmg)] for e in ev_by[f].sort_values('day').itertuples()]
        if f in ins_by:
            g = ins_by[f]
            season_rows = g.groupby(['year', 'ci', 'g']).indemnity_usd.sum().reset_index()
            rec['ins'] = [[int(r.year - YEARS[0]), int(r.ci), int(r.g), int(r.indemnity_usd)] for r in season_rows.itertuples() if r.indemnity_usd >= 1]
            m = g[g.loss_month.notna() & (g.loss_month > 0)]
            ly = m.loss_year.fillna(m.year)
            month_rows = m.assign(li=(ly - YEARS[0]).astype(int), mo=m.loss_month.astype(int)).groupby(['ci', 'li', 'mo']).indemnity_usd.sum().reset_index()
            rec['insm'] = [[int(r.ci), int(r.li), int(r.mo), int(r.indemnity_usd)] for r in month_rows.itertuples() if 0 <= r.li < NY and r.indemnity_usd >= 1]
        (APP / 'county' / f'{f}.json').write_text(json.dumps(rec, separators=(',', ':')))

    # ---------- daily files ----------
    log('daily files')
    wide = {ch: np.full((len(DATES), len(order)), np.nan, np.float32) for ch in CHANNELS}
    di = {d: i for i, d in enumerate(DATES)}
    for y in YEARS:
        w = pd.read_parquet(NAT / 'weather' / f'daily_{y}.parquet')
        r = w.date.map(di).to_numpy(); cc = w.fips.map(pos).to_numpy(); ok = np.isfinite(r) & np.isfinite(cc); r, cc = r[ok].astype(int), cc[ok].astype(int)
        wide['tmax'][r, cc] = w.tmax_c.to_numpy()[ok]; wide['tmin'][r, cc] = w.tmin_c.to_numpy()[ok]; wide['pcpn'][r, cc] = w.pcpn_mm.to_numpy()[ok]
        pw = NAT / 'power' / f'daily_{y}.parquet'
        if pw.exists():
            p = pd.read_parquet(pw)
            r = p.date.map(di).to_numpy(); cc = p.fips.map(pos).to_numpy(); ok = np.isfinite(r) & np.isfinite(cc); r, cc = r[ok].astype(int), cc[ok].astype(int)
            for ch, col in POWER.items():
                wide[ch][r, cc] = p[col].to_numpy()[ok]
    rain = pd.DataFrame(wide['pcpn'])
    wide['rain7'] = rain.rolling(7, min_periods=7).sum().to_numpy(np.float32)
    wide['rain30'] = rain.rolling(30, min_periods=30).sum().to_numpy(np.float32)
    steps = np.arange(len(DATES), dtype=float)[:, None].repeat(len(order), 1)
    last_wet = pd.DataFrame(np.where(wide['pcpn'] >= 2.5, steps, np.nan)).ffill().to_numpy()
    wide['dry'] = np.where(np.isfinite(wide['pcpn']), np.clip(steps - last_wet, 0, 365), np.nan).astype(np.float32)
    wide['wb30'] = (wide['rain30'] - pd.DataFrame(wide['et0']).rolling(30, min_periods=30).sum().to_numpy()).astype(np.float32)
    years_of = DATES.year.to_numpy()
    for y in YEARS:
        rows = years_of == y
        (APP / 'daily' / str(y)).mkdir()
        for ch, sc in zip(CHANNELS, SCALE):
            pack(wide[ch][rows].T, sc).tofile(APP / 'daily' / str(y) / f'{ch}.bin')
    if WITH_PREDICTIONS:
        # 2026–2028: the storage channels fade from Dec 31, 2025 (Delta Delta); the rest are the calendar-day normal.
        df = O.daily_future()
        if df:
            for y, chans in df.items():
                (APP / 'daily' / str(y)).mkdir(exist_ok=True)
                for ch, sc in zip(CHANNELS, SCALE):
                    pack(chans[ch], sc).tofile(APP / 'daily' / str(y) / f'{ch}.bin')
            daily_predicted = sorted(df)
            log(f'  daily/<year>/<ch>.bin for {daily_predicted}: storage channels faded, the rest the normal')
        else:
            daily_predicted = []
            log('  no Delta Delta outputs yet: no daily files past 2025')
    else:
        daily_predicted = []
    # per-county daily: [channel][day], all 26 years
    for j, f in enumerate(order):
        np.stack([pack(wide[ch][:, j], sc) for ch, sc in zip(CHANNELS, SCALE)]).tofile(APP / 'county' / f'{f}.daily.bin')
    # normals by calendar slot
    slot = np.array([(pd.Timestamp(2000, d.month, d.day) - pd.Timestamp(2000, 1, 1)).days for d in DATES])
    def by_slot(a, smooth):
        s = pd.DataFrame(a).groupby(slot).mean().reindex(range(366)).interpolate(limit_direction='both')
        if smooth:
            s = pd.concat([s.iloc[-7:], s, s.iloc[:7]]).rolling(15, center=True, min_periods=1).mean().iloc[7:-7]
        return s.to_numpy().T
    normals = np.stack([pack(by_slot(wide['rain30'], False), 1), pack(by_slot(wide['tmax'], True), 10), pack(by_slot(wide['vpd'], True), 100),
                        pack(by_slot(wide['wb30'], False), 1), pack(by_slot(wide['soil'], True), 1)])
    normals.tofile(APP / 'daily' / 'normals.bin')

    # ---------- geometry and index ----------
    log('index')
    geo = json.loads((NAT / 'counties' / 'counties.geojson').read_text())
    rings_of = {}
    for feat in geo['features']:
        g = feat['geometry']; polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
        rings = []
        for poly in polys:
            ring, last = [], None
            for lon, lat in poly[0]:
                pt = [round(lon, 3), round(lat, 3)]
                if pt != last: ring.append(pt)
                last = pt
            rings.append(ring)
        rings_of[feat['properties']['fips']] = rings
    (APP / 'geo.json').write_text(json.dumps([[f, rings_of.get(f, [])] for f in order], separators=(',', ':')))
    soil = pd.read_parquet(NAT / 'soil' / 'soil_county.parquet').set_index('fips')
    cities = pd.read_parquet(NAT / 'cities' / 'cities.parquet')
    cities = cities[cities.population >= 2500].sort_values('population', ascending=False)
    r1 = lambda v, nd=1: None if pd.isna(v) else round(float(v), nd)
    d2 = (dr.worst >= 3).astype(np.float32)
    share = dr.assign(d2=d2, state=dr.fips.str[:2]).groupby(['state', 'w']).d2.mean().unstack('w').reindex(columns=range(len(weeks))).fillna(0)
    if future_drought:
        fs = pd.DataFrame((future_drought['level'] >= 3).astype(np.float32).T, index=order); fs['state'] = fs.index.str[:2]
        fs = fs.groupby('state').mean()
        for j in range(fs.shape[1]):
            share[len(weeks) - fs.shape[1] + j] = fs.iloc[:, j].reindex(share.index).fillna(0).to_numpy()
    fips_state = dict(zip(c.fips.str[:2], c.state))
    drought_share = {fips_state[st]: [int(round(v * 100)) for v in row] for st, row in share.iterrows() if st in fips_state}
    index = {
        'droughtShare': drought_share,
        'years': OUT_YEARS, 'observedThrough': int(YEARS[-1]), 'dailyPredicted': daily_predicted, 'weekStart': str(pd.Timestamp(weeks[0]).date()), 'nWeeks': len(weeks), 'weekYears': week_years,
        'daily': {'channels': CHANNELS, 'scale': SCALE, 'missing': MISSING, 'normals': ['rain30', 'tmax', 'vpd', 'wb30', 'soil'], 'normalScale': [1, 10, 100, 1, 1]},
        'season': {'crop': [[n, sc] for n, _, sc in CROP_FIELDS], 'common': [[n, sc] for n, _, sc in COMMON_FIELDS], 'crops': list(CROPS.values()), 'lossGroups': LOSS_GROUPS},
        'states': {code: name for code, name in sorted(set(zip(c.state, c.state_name)))},
        'counties': [{'f': f, 'n': n, 's': s, 'c': [round(lon, 3), round(lat, 3)],
                      'aws': r1(soil.aws_100cm_mm.get(f), 0), 'dr': r1(soil.droughty_pct.get(f), 1),
                      'nc': {k: r1(soil[col].get(f), 2) for k, col in [('C', 'nccpi_corn'), ('S', 'nccpi_soy'), ('W', 'nccpi_sg'), ('G', 'nccpi_corn'), ('T', 'nccpi_cotton'), ('R', 'nccpi_corn')] if f in soil.index and pd.notna(soil[col].get(f))},
                      'crops': crops_of.get(f, [])}
                     for f, n, s, lon, lat in zip(c.fips, c.county, c.state, c.lon, c.lat)],
        'cities': [[r.name, r.state, r.fips, round(float(r.lon), 3), round(float(r.lat), 3), int(r.population)] for r in cities.itertuples() if r.fips in pos],
    }
    (APP / 'index.json').write_text(json.dumps(index, separators=(',', ':')))
    if WITH_PREDICTIONS:
        (APP / 'predict').mkdir(exist_ok=True)
        # Day-by-day prediction channels (drought chance), one int16 file per year like the daily weather.
        dp = O.daily_predictions()
        if dp:
            for y, arr in dp['years'].items():
                (APP / 'predict' / str(y)).mkdir(exist_ok=True)
                for j, ch in enumerate(dp['layout']['channels']):
                    arr[j].tofile(APP / 'predict' / str(y) / f'{ch}.bin')
            log(f"  predict/<year>/<channel>.bin: {', '.join(dp['layout']['channels'])}, {len(dp['years'])} years")
        st = O.static_channels()
        if st:
            st['array'].tofile(APP / 'predict' / 'static.bin')
            log(f"  predict/static.bin: {', '.join(st['layout']['channels'])}")
        (APP / 'predict' / 'index.json').write_text(json.dumps(O.predict_index_with_daily(dp['layout'] if dp else None, st['layout'] if st else None), separators=(',', ':')))

    # ---------- api/: small JSON files for the MCP Worker (10 ms of CPU per request: it cannot parse the big files) ----------
    log('api files')
    (APP / 'api' / 'county').mkdir(parents=True); (APP / 'api' / 'season').mkdir(parents=True)
    def unpack(arr, scale, j):
        row = arr[j].astype(float)
        return [None if v == MISSING else round(v / scale, 3) for v in row]
    crop_bins = {k: np.fromfile(APP / 'season' / f'{k}.bin', dtype='<i2').reshape(len(CROP_FIELDS), len(order), NY) for k in CROPS.values()}
    crop_status = {k: (APP / 'season' / f'{k}.status').read_text() for k in CROPS.values()}
    common_bin = np.fromfile(APP / 'season' / 'common.bin', dtype='<i2').reshape(len(COMMON_FIELDS), len(order), NY)
    cf = {n: (f, sc) for f, (n, _, sc) in enumerate(CROP_FIELDS)}
    cm = {n: (f, sc) for f, (n, _, sc) in enumerate(COMMON_FIELDS)}
    seasons = {}
    for j, f in enumerate(order):
        detail = json.loads((APP / 'county' / f'{f}.json').read_text())
        g = lambda name: unpack(common_bin[cm[name][0]], cm[name][1], j)
        nm = g('nm')
        rec = {'f': f, 'n': c.county.iloc[j], 's': c.state.iloc[j], 'c': index['counties'][j]['c'], 'aws': index['counties'][j]['aws'], 'dr': index['counties'][j]['dr'],
               'nc': index['counties'][j]['nc'], 'd': {}, 'ir': {}, 'sw': {},
               'md': None if all(v is None for v in nm) else {'nm': nm, 'nx': g('nx'), 'em': g('em'), 'na': g('na'), 'pk': g('pk')},
               'fz': {'ls': g('ls'), 'ff': g('ff'), 'sr': g('sr'), 'sp': g('sp'), 'fd': g('fd')}, 'wkc': detail.get('wkc'), 'ev': detail.get('ev', []), 'ins': detail.get('ins', [])}
        for k in crops_of.get(f, []):
            b = crop_bins[k]; v = lambda name: unpack(b[cf[name][0]], cf[name][1], j)
            st = crop_status[k][j * NY:(j + 1) * NY]
            rec['d'][k] = {'y': v('y'), 'a': v('a'), 'st': st, 'ap': v('ap'), 'ah': v('ah'), 'pr': v('pr'), 'pa': v('pa'), 'tv': v('tv'), 'ht': v('ht'), 'gd': v('gd'), 'sv': v('sv'), 'wk': v('wk'), 'ds': v('ds')}
            if WITH_PREDICTIONS:
                rec['d'][k]['rg'] = {'yl': v('yl'), 'yh': v('yh'), 'rl': v('rl'), 'rh': v('rh'), 'pl': v('pl'), 'ph': v('ph')}
            sh = v('sh')
            if any(x is not None for x in sh):
                rec['ir'][k] = {'sh': sh, 'yi': v('yi'), 'yn': v('yn')}
            rec['sw'][k] = {'hn': v('hn'), 'fh': v('fh'), 'dry': v('dry'), 'hr': v('hr')}
            paid = [round(sum((v(f'i{gidx}')[y] or 0) for gidx in range(8)) * 1000) for y in range(NY)]
            seasons.setdefault(f"{c.state.iloc[j]}-{k}", {})[f] = {'n': c.county.iloc[j], 'y': rec['d'][k]['y'], 'a': rec['d'][k]['a'], 'st': st, 'ap': rec['d'][k]['ap'],
                                                                 'sv': rec['d'][k]['sv'], 'wk': rec['d'][k]['wk'], 'pa': rec['d'][k]['pa'], 'ht': rec['d'][k]['ht'], 'ins': paid}
        (APP / 'api' / 'county' / f'{f}.json').write_text(json.dumps(rec, separators=(',', ':')))
    for key, rows in seasons.items():
        (APP / 'api' / 'season' / f'{key}.json').write_text(json.dumps(rows, separators=(',', ':')))
    (APP / 'api' / 'index.json').write_text(json.dumps({
        'years': OUT_YEARS, 'observedThrough': int(YEARS[-1]), 'weekStart': index['weekStart'], 'states': index['states'],
        'daily': {'channels': CHANNELS, 'scale': SCALE, 'missing': MISSING, 'days': len(DATES), 'normals': {'channels': index['daily']['normals'], 'scale': index['daily']['normalScale'], 'days': 366}},
        'counties': [{'f': x['f'], 'n': x['n'], 's': x['s'], 'i': j, 'c': x['c'], 'crops': x['crops']} for j, x in enumerate(index['counties'])],
        'cities': index['cities'],
    }, separators=(',', ':')))

    total = sum(p.stat().st_size for p in APP.rglob('*') if p.is_file())
    log(f'wrote {APP.relative_to(REPO)}: {sum(1 for p in APP.rglob("*") if p.is_file()):,} files, {total / 1e6:.0f} MB; index {(APP / "index.json").stat().st_size / 1e6:.2f} MB, geo {(APP / "geo.json").stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
