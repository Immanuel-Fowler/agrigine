# National data pipeline

Pulls Agrigine's data for **every county in the lower 48 + DC** (3,109 counties), 2000–2025, six crops (corn, soybeans, winter wheat, grain sorghum, upland cotton, rice). Every source is public and needs **no account and no API key**. Output goes to `data/national/<source>/` as parquet; raw downloads are cached in `data/national/raw/` (git-ignored) so re-runs only fetch what is missing.

```bash
cd notebooks && source .venv/bin/activate && cd ..     # any Python 3.11+ with pandas, pyarrow, requests, geopandas, pyogrio
python3 pipeline/pull_all.py                           # everything, in order
python3 pipeline/pull_all.py nass soil                 # just some steps
```

| Step | Source (no account) | What it writes | Size / time |
|---|---|---|---|
| `counties` | Census cartographic boundaries 1:500k | `counties/counties.parquet` (fips, name, state, centroid, land area), `counties.geojson` (simplified ~500 m, 3 MB) | seconds |
| `nclimgrid` | NOAA nClimGrid-Daily county averages (open data bucket) | `weather/daily_<year>.parquet`: fips, date, tmax_c, tmin_c, tavg_c, pcpn_mm | 1.15M rows/year, ~5 min |
| `usdm` | U.S. Drought Monitor data services, one request per state | `drought/drought_weekly.parquet`: fips, map_date, none_pct, D0–D4 (cumulative % of area), dsci | ~4.2M rows, ~5 min |
| `nass` | USDA NASS QuickStats bulk crops file (1.1 GB gz, resumable download) | `nass/nass_county.parquet`: fips, crop, year, practice (all / irrigated / non_irrigated), yield, acres planted and harvested, production, status; `units.json` | ~15 min |
| `soil` | USDA NRCS Soil Data Access, two SQL queries per state | `soil/soil_county.parquet`: aws_100cm_mm, droughty_pct, nccpi_corn / soy / sg / cotton (area-weighted over the county's map units) | ~10 min |
| `rma` | USDA RMA Cause of Loss yearly files | `insurance/cause_of_loss.parquet`: year, fips, crop, cause, cause_group, loss month, policies, indemnity | ~5 min |
| `storms` | NOAA Storm Events yearly files | `storms/storm_events.parquet`: county-filed events with type, magnitude, crop and property damage | ~5 min |
| `cities` | Census Gazetteer + population estimates | `cities/cities.parquet`: places with population, assigned to their county | 1 min |
| `power` | NASA POWER point API at each county centroid (MERRA-2) | `power/daily_<year>.parquet`: vpd_kpa, et0_mm (FAO-56), srad_wm2, wind_ms, rh_pct, soil_wetness_pct | 3,109 requests, ~1 h |
| `modis` | NASA MODIS MOD13Q1 via the ORNL DAAC subsets API | `modis/modis_16day.parquet` and `modis_county.parquet`: NDVI/EVI per composite and per year, sampled in a 9 × 9 km box at the centroid | ~200k requests, many hours; resumable |

## Definitions that match the hackathon starter

Yields are NASS `reported` only; `status` is `reported`, `suppressed` ((D) withheld) or `not_reported`. Soil: `aws_100cm_mm` = muaggatt.aws0100wta × 10, `droughty_pct` = share of county area with ≤ 152 mm, NCCPI from the cointerp crop submodels, component-weighted. DSCI = Σ (exclusive category share × level). Cotton yields are lb/acre and production in 480-lb bales; rice yields lb/acre and production cwt (NASS units, listed in `nass/units.json`).

## Known differences from the starter data

- Weather is nClimGrid-Daily (5 km grid averaged over the county), not ACIS station interpolation; values differ slightly.
- MODIS is a centroid sample, not a full-county mean; large western counties are least representative.
- Soil is aggregated over county overlaps (`laoverlap`), so a county split across survey areas combines them; the starter's numbers differ by a few percent.

## Running the MODIS pull on another machine

The MODIS pull is the slow one (~186,000 small requests to NASA's ORNL API; the server's rate, not the computer, sets the pace: about 4 days with 24 workers). `pipeline/remote_modis.sh` runs it on any Linux box you can ssh into and brings the results back:

```bash
pipeline/remote_modis.sh push   user@host        # the puller, the county list, and what is already pulled
pipeline/remote_modis.sh start  user@host ~/agrigine-modis 24   # detached; survives logging out
pipeline/remote_modis.sh status user@host        # the progress line, running or not
pipeline/remote_modis.sh fetch  user@host        # copy the pulled counties (and the parquet when done) back here
pipeline/remote_modis.sh stop   user@host
```

Progress is per county file, so `fetch` works mid-run and both machines can even take turns. Once everything is back, `python3 pipeline/modis.py` here finishes any stragglers and writes `data/national/modis/modis_county.parquet`; then `python3 pipeline/build_app.py --with-predictions`.
