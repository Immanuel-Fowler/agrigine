"""Every county in the lower 48 + DC: FIPS, name, state, land area, centroid, simplified boundary.

Source: U.S. Census Bureau cartographic boundary file (1:500k), public domain, no account.
Writes data/national/counties/counties.parquet and counties.geojson (boundaries simplified for the map).
"""
import io
import json
import zipfile

import geopandas as gpd

from common import EXCLUDE_STATES, NAT, REPO, get, log, write

URL = 'https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip'
OUT = NAT / 'counties'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log('downloading Census county boundaries')
    z = zipfile.ZipFile(io.BytesIO(get(URL).content))
    z.extractall(OUT / 'shp')
    g = gpd.read_file(OUT / 'shp' / 'cb_2023_us_county_500k.shp')
    g = g[~g.STATEFP.isin(EXCLUDE_STATES)].copy()
    g['fips'] = g.GEOID.astype(str)
    cen = g.to_crs(5070).geometry.centroid.to_crs(4326)       # centroid on an equal-area projection, back to lon/lat
    g['lon'], g['lat'] = cen.x.round(4), cen.y.round(4)
    g['land_km2'] = (g.ALAND / 1e6).round(1)
    tab = g[['fips', 'NAME', 'STUSPS', 'STATE_NAME', 'lon', 'lat', 'land_km2']].rename(columns={'NAME': 'county', 'STUSPS': 'state', 'STATE_NAME': 'state_name'})
    tab = tab.sort_values('fips').reset_index(drop=True)
    write(tab, OUT / 'counties.parquet')
    # Boundaries for the globe: simplified to ~500 m so all 3,100 counties stay under ~8 MB.
    geo = g[['fips', 'geometry']].to_crs(4326)
    geo['geometry'] = geo.geometry.simplify(0.005, preserve_topology=True)
    (OUT / 'counties.geojson').write_text(json.dumps(json.loads(geo.to_json()), separators=(',', ':')))
    log(f'{len(tab):,} counties; geojson {(OUT / "counties.geojson").stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
