# Agrigine

An open-source research tool for county farm data that farmers can use too. Agrigine puts 26 years (2000–2025) of crop, weather, drought, soil, satellite, storm and crop-insurance data for **every county in the lower 48 states** on a 3D globe, for corn, soybeans, winter wheat, grain sorghum, cotton and rice. Click a county to see its full profile, or build a report to print or export. Every source is public and needs no account or API key, so anyone can rebuild the whole dataset.

It started as the DSU *Data to Harvest* hackathon entry (October 17–18, 2026) on four states; it now covers the country and is maintained as an open-source project. The hackathon write-up is kept at the end of this file.

## Who it is for, and what they decide

**Users:** farmers and gardeners, and environmental researchers.

**Decisions:** a farmer or gardener uses it to plan a season: when it is safe to plant (frost risk by date), how much drought and heat to expect (the chance of severe drought in the next 4 and 8 weeks, the typical weather for any date), what yield a season is heading for as it unfolds, and, with their own records, what their fields are likely to produce. A researcher uses it to compare counties and years across 26 years of crop, drought, weather, soil, satellite, storm and insurance data, build and share reports, and check how each forecast performed on years it never saw.

**Evidence, checked on years not used to build it:** every prediction in the app was tested by predicting 2016–2025 from earlier years only (frost dates: built on 2000–2018, tested on 2019–2025). The scores, splits and parameters are in [BENCHMARKS.md](BENCHMARKS.md) and under *Predictive modeling* below. Where a model did not beat the simple baseline, the app shows the baseline and says so.

**The tool:** a web app, used without reading code.
- **Use it:** <https://agrigine.pages.dev>. Explore needs no account; Report and Predict ask you to sign in because they save to your account.
- **Run it locally:** `cd agrigine && npm install && npm run dev`, then open <http://localhost:3000>. Needs Node 20+ and the data files in `agrigine/public/data/` (1.6 GB, not in git): download the latest *data* release from GitHub and unzip it there, or build it yourself below.
- **Rebuild the data from the sources:** `python3 pipeline/pull_all.py` (about 2 hours of downloads, no accounts or keys; MODIS runs longer), then `python3 pipeline/derive.py` and `python3 pipeline/build_app.py`. Python 3.11+ with pandas, pyarrow, requests and geopandas. See [pipeline/README.md](pipeline/README.md).
- **Retrain the models:** the three notebooks in `notebooks/`, in order (see *How a forecast gets into the app*).

The app itself is TypeScript (Next.js); the data pipeline and every model are Python (`pipeline/`, `notebooks/`), and the notebooks run on their own as Jupyter notebooks.

<details>
<summary><b>Codebase structure</b> (click to expand)</summary>

```text
DSU-Hackathon/
├── README.md                         # this file
├── ARCHITECTURE.md                   # why the app is shaped this way: frontend, globe, backend, models, hosting
├── BENCHMARKS.md                     # every model's held-out test scores
├── pipeline/                         # the national data pipeline (Python); see "How the data is stored"
│   ├── README.md                     # every source, what each step writes, sizes and run times
│   ├── pull_all.py                   # runs every pull in order; each skips what it already has
│   ├── common.py                     # paths, years, the county list, polite HTTP with retries
│   ├── counties.py                   # Census county boundaries → counties.parquet, counties.geojson
│   ├── nclimgrid.py                  # NOAA nClimGrid-Daily: daily Tmax/Tmin/rain for every county
│   ├── usdm.py                       # U.S. Drought Monitor weekly county maps
│   ├── nass.py                       # USDA NASS QuickStats bulk file: yields, acres, production, irrigation
│   ├── soil.py                       # USDA NRCS Soil Data Access: soil water, drought-prone share, NCCPI
│   ├── rma.py  storms.py  cities.py  # RMA cause of loss, NOAA Storm Events, Census places
│   ├── power.py                      # NASA POWER: soil moisture, VPD, ET0, sunlight, wind, humidity
│   ├── modis.py                      # NASA MODIS greenness via the ORNL subsets API
│   ├── derive.py                     # the season table (county × crop × year), freeze dates, monthly weather
│   └── build_app.py                  # writes agrigine/public/data/ in the layout the app loads
├── data/national/                    # pipeline output (gitignored): one parquet table per source, raw/ caches
├── notebooks/                        # predictive modeling; see "Predictive modeling"
│   ├── directions_check.py           # the hackathon's held-out checks (four-state data) → directions_check.md
│   ├── Agrigine_Forecasts.ipynb      # 2026–2028 season forecasts: 4 candidate models, tested on 2016–2025
│   ├── Agrigine_Daily_Predictions.ipynb  # day by day: season yield, drought chance, frost risk, typical weather
│   ├── Agrigine_2026_2028.ipynb      # every layer for every day of 2026–2028, pre-run into app files
│   ├── Predictive_Model.ipynb        # the team's original Colab notebook, kept for reference
│   ├── forecasts/                    # model outputs: forecasts CSV, test scores, saved models (.joblib)
│   └── .venv/                        # Python with the pinned versions (gitignored)
├── agrigine/                         # the web app (Next.js) and its data pipeline
│   ├── app/                          # pages
│   │   ├── layout.tsx                # fonts and page metadata
│   │   ├── globals.css               # all styles: light/dark color tokens, print styles
│   │   ├── page.tsx                  # /         Explore: the globe
│   │   ├── reports/page.tsx          # /reports  report builder
│   │   ├── account/page.tsx          # /account  sign in, create account, reset password
│   │   ├── data/page.tsx             # /data     my farm data: upload, compare, download, delete
│   │   └── predict/page.tsx          # /predict  your farm's models, and what's predicted for every county
│   ├── components/
│   │   ├── Explorer.tsx              # Explore page: state, camera, keyboard, URL sync
│   │   ├── GlobeMap.tsx              # deck.gl globe/map, county layers, city dots, hover card
│   │   ├── LayersPanel.tsx           # layer picker, filtering key, reference layers
│   │   ├── Timeline.tsx              # the horizontal date dial
│   │   ├── SearchBox.tsx             # city, county and state search
│   │   ├── TopBar.tsx, NavSwitch.tsx # header with the Explore / Report / Predict switch and profile button
│   │   ├── PredictDateNote.tsx       # on Predict: the date someone typed past the predictions
│   │   ├── charts.tsx                # SVG charts used in profiles
│   │   ├── profile/                  # ProfilePanel.tsx + tabs.tsx: county and state profiles
│   │   ├── account/                  # sign-in forms, account button, farm data page
│   │   ├── predict/                  # FarmPredict.tsx: set your farm's location, build and save its models
│   │   └── report/                   # report builder
│   │       ├── ReportBuilder.tsx     # settings panel, live preview, save/print/CSV
│   │       ├── blocks.tsx            # block registry: the 10 report block types
│   │       └── ReportCharts.tsx      # print-friendly SVG charts
│   ├── lib/
│   │   ├── metrics.ts                # every map layer: how to read it, color it, format it
│   │   ├── state.ts                  # Explore state (reducer) and URL parsing
│   │   ├── daily.ts                  # dates, and the daily weather reader (per-channel year files, per-county files)
│   │   ├── predict.ts                # reader for the prediction files: season yield, drought chance, frost
│   │   ├── data.ts                   # loads the index, outlines and season files; crops and county detail on demand
│   │   ├── compute.ts, bins.ts, colors.ts   # turning values into map colors
│   │   ├── insurance.ts, storms.ts          # insurance and storm summaries
│   │   ├── constants.ts, format.ts, types.ts
│   │   ├── supabase.ts, account.ts   # sign-in session, and saved reports, shares and farm records
│   │   ├── farmcsv.ts                # reads and checks farmers' CSV uploads
│   │   ├── farmmodel.ts              # the farm models, fitted in the browser, and county-from-location
│   │   └── report/                   # report settings format, saving, places, CSV export
│   ├── public/data/                  # files the browser downloads (1.6 GB, gitignored; built by pipeline/build_app.py)
│   │   ├── index.json                # every county: name, place, soil, crops; cities; states; file layouts
│   │   ├── geo.json                  # county outlines
│   │   ├── season/                   # common.bin + one <crop>.bin per crop: [field][county][year] int16
│   │   ├── drought/<year>.bin        # the year's weekly Drought Monitor maps for every county
│   │   ├── storms/<year>.json        # the year's storm reports by county
│   │   ├── county/<fips>.json        # one county's storm reports, insurance rows, weekly drought
│   │   ├── county/<fips>.daily.bin   # one county's daily weather, every channel, 2000–2025
│   │   ├── daily/<year>/<channel>.bin  # one channel for every county, one year (what the map colors by)
│   │   ├── daily/normals.bin         # 2000–2025 averages by calendar day
│   │   ├── predict/                  # written by the notebooks (being retrained on the national data)
│   │   └── api/                      # small per-county and per-state files the MCP server reads
│   ├── worker/                       # MCP server on Cloudflare Workers (own package.json)
│   │   ├── src/index.ts              # MCP protocol: JSON-RPC over HTTP at /mcp
│   │   ├── src/tools.ts              # the 14 tools: public data, account reads, account writes
│   │   ├── src/data.ts               # reads and caches the site's /data files
│   │   └── wrangler.jsonc            # Worker name and the data URL
│   ├── docs/                         # UI brief for AI, UI inventory, meteorology data plan
│   ├── README.md                     # app run and rebuild steps
│   ├── AGENTS.md                     # Next.js notes for AI coding agents
│   └── package.json  next.config.ts  tsconfig.json  eslint.config.mjs
└── docs/                             # the hackathon brief and dataset specification, kept for reference
```

</details>

## How the data is stored

There is no database. Everything is files, in three layers, and every layer is rebuilt by code in this repo from public sources that need no account or key:

1. **`data/national/raw/`**: what the pullers downloaded, a cache (gitignored). A re-run only fetches what is missing.
2. **`data/national/<source>/`**: one clean parquet table per source (gitignored, ~600 MB). This is the layer for analysis and for the notebooks.
3. **`agrigine/public/data/`**: compact copies of layer 2 in the layout the web app and the MCP server load (gitignored, 1.6 GB). Built in one step, deployed to Cloudflare Pages, and attached to GitHub releases so a clone doesn't have to rebuild it.

Rules that hold everywhere:

- **Every table joins on `fips`**, the 5-digit county code, always as text (`06001`, never `6001`).
- **Coverage:** 3,109 counties, the lower 48 states and DC, 2000–2025. Six crops: corn, soybeans, winter wheat, grain sorghum, upland cotton, rice. Alaska, Hawaii and the territories are left out because NASS publishes almost no county yields for these crops there.
- **Season windows** are fixed per crop: corn May 1–Sep 30, soybeans May 1–Oct 31, sorghum Jun 1–Oct 31, winter wheat Sep 1–Jun 30 (its year is the harvest year, so wheat 2012 runs from Sep 2011), cotton Apr 15–Oct 31, rice Apr 1–Sep 30.
- **Units are NASS's:** bushels per acre for corn, soybeans, wheat and sorghum; pounds per acre for cotton and rice; production in bushels, 480-lb bales and hundredweight respectively.

### The sources, and the table each one becomes

`python3 pipeline/pull_all.py` runs these in order. Each writes one table under `data/national/` and skips work it has already done, so it can be stopped and resumed. Details, sizes and run times are in [pipeline/README.md](pipeline/README.md).

| Table | One row is | Source (public, no account) | Step |
|---|---|---|---|
| `counties/counties.parquet`, `counties.geojson` | A county: name, state, centroid, land area; simplified outline | U.S. Census cartographic boundaries, 1:500k | `counties.py` |
| `weather/daily_<year>.parquet` | A county × day: high, low, mean, rain (1.15M rows a year) | NOAA nClimGrid-Daily county averages, from NOAA's open data bucket (replaces the ACIS station pulls the hackathon used) | `nclimgrid.py` |
| `drought/drought_weekly.parquet` | A county × week: % of area in D0–D4 (cumulative) and the DSCI (4.2M rows) | U.S. Drought Monitor data services | `usdm.py` |
| `nass/nass_county.parquet` | A county × crop × year × practice (all / irrigated / non-irrigated): yield, planted and harvested acres, production, status (reported / suppressed / not reported) | USDA NASS QuickStats bulk crops file (1.1 GB, streamed and filtered) | `nass.py` |
| `soil/soil_county.parquet` | A county: plant-available water in the top 100 cm, share of drought-prone soil, NCCPI for corn, soybeans, small grains and cotton | USDA NRCS Soil Data Access (SSURGO), area-weighted over the county's map units | `soil.py` |
| `insurance/cause_of_loss.parquet` | A county × crop × crop year × cause × month of loss: payouts and policies paid, with causes folded into eight groups | USDA RMA Cause of Loss yearly files | `rma.py` |
| `storms/storm_events.parquet` | One county-filed storm report (935,260): date, type, size, crop and property damage | NOAA NCEI Storm Events | `storms.py` |
| `cities/cities.parquet` | One place with population, assigned to the county that contains it | U.S. Census Gazetteer and population estimates | `cities.py` |
| `power/daily_<year>.parquet` | A county × day: air dryness (VPD), crop water demand (FAO-56 ET0), sunlight, wind, humidity, root-zone soil wetness | NASA POWER point API at each county centroid (MERRA-2) | `power.py` |
| `modis/modis_16day.parquet`, `modis_county.parquet` | A county × 16-day composite, and per year: NDVI and EVI mean, peak, peak date | NASA MODIS MOD13Q1 through the ORNL DAAC subsets API, sampled in a 9 × 9 km box at the centroid | `modis.py` |
| `season/season.parquet` | A county × crop × year: yield and its anomaly vs the county trend, acres, production, season rain (and vs normal), mean temperature, heat days, GDD, worst drought level, weeks in D2+, mean DSCI, hot nights, flowering heat days, longest dry spell, heavy-rain days | Computed from the tables above with the hackathon's definitions | `derive.py` |
| `season/freeze.parquet`, `season/monthly.parquet` | A county × year: last spring and first fall freeze, spring rain; a county × month: rain and mean high | Computed from the daily weather | `derive.py` |

How some values are made:

- **Yield anomaly** is the residual of an ordinary least-squares trend through the county's 2000–2025 yields, divided by the fitted value; NaN with fewer than 10 reported yields.
- **Growing degree days** use crop base and cap temperatures (corn and soybeans 10/30 °C, wheat 0/26, sorghum 10/38, cotton 15.6/35, rice 10/35).
- **Drought in a season** counts the weekly maps whose date falls in the window: the worst level with more than 1% of the county, weeks with D2+ on more than 1%, and the mean DSCI.
- **Crop water demand (ET0)** is FAO-56 Penman–Monteith from POWER's temperature, humidity, wind and sunlight; **air dryness (VPD)** from temperature and humidity.
- **Insurance causes** fold RMA's many cause names into drought, heat, too wet, hail, wind, freeze, price decline and other. Price decline is a market loss, not crop damage.
- **Storm reports** are only the ones NOAA files by county (hail, wind, tornadoes, floods). Zone-filed events (drought, heat, winter storms) are not included.

### What the web app loads

One file could not hold 3,109 counties, so `pipeline/build_app.py` splits the data by what a screen needs at once. The browser starts with about 10 MB and fetches the rest as you go:

| File | Holds | Loaded when |
|---|---|---|
| `index.json` (0.8 MB) | Every county's name, state, centroid, soil and crops; cities; state names; the layout of every other file; each state's weekly share of counties in severe drought (for the timeline) | At start |
| `geo.json` (2 MB) | Every county's outline | At start |
| `season/common.bin` (5 MB) | County-wide season fields as `[field][county][year]` int16: greenness, freeze dates, spring rain, monthly rain and highs | At start |
| `season/<crop>.bin` (5.5 MB each) + `.status` | One crop's season fields for every county: yield and anomaly, acres, production, season weather and drought, derived weather, irrigation, insurance payouts by cause group, storm counts and damage by season | When that crop is selected |
| `daily/<year>/<channel>.bin` (2.3 MB) | One daily measure for every county, one year | When the map colors by a day-by-day layer, for the year on the dial |
| `daily/normals.bin` | 2000–2025 averages by calendar day | With the first daily layer |
| `drought/<year>.bin` (0.7 MB) | That year's weekly Drought Monitor maps for every county | With the year on the dial |
| `storms/<year>.json` | That year's storm reports by county | With the "storms in the last 7 days" layer |
| `county/<fips>.json` | One county's full storm list, insurance rows by season and by month, weekly drought | When a county's profile opens |
| `county/<fips>.daily.bin` (250 KB) | One county's daily weather, every channel, 2000–2025 | When a county's profile opens, or a report needs it |
| `api/` | Small per-county and per-state JSON files | By the MCP server, which has 10 ms of CPU per request |

Every scale and field order is written into `index.json`, so the app reads the layout from the data rather than hard-coding it. The reader code is `agrigine/lib/data.ts` (index, outlines, season files, county detail) and `agrigine/lib/daily.ts` (daily channels, per-county files, drought weeks).

## Predictive modeling

> **Status.** The models and scores below were built on the hackathon's four-state data. The pipeline is now national, and the notebooks are being rewritten to train on `data/national/`; until that lands, the app shows records only (2000–2025) and the predicted layers are empty. The methods and the test protocol stay the same.

Every layer in the app is predicted, for every county and every day, through December 31, 2028. Drag the date dial past 2025 and everything on screen is a prediction, marked **Predicted**. The work is in three notebooks in `notebooks/`, which write their results into the app's own file formats.

### What's predicted, and how

The rule: use a model only where it beats a simple baseline on years it never saw; otherwise say what's typical. Each of 2016–2025 was predicted using only earlier seasons, and the scores below come from that test.

| What | Method | How it tested |
|---|---|---|
| **Yields, 1–3 seasons ahead** | Four candidates per crop and horizon (county average, county trend, gradient boosting, neural network); the winner must cut the county average's error by 5% | Corn 41% and soybeans 46% better than the county average (county trend wins); sorghum 21–31% (gradient boosting, neural network); wheat 8% |
| **A season's yield, day by day** | Gradient boosting on season-to-date rain, heat, water balance, soil moisture and drought; centered on the trend, with rules that more heat or drought can only lower it | Soybeans 11% closer than the trend at harvest. Corn, wheat and sorghum don't beat the trend yet, so they're labeled experimental. On August 1 its inspection list catches 36% of corn losses (drought list: 33%) and 43% of soybean losses (40%) |
| **Chance of severe drought in 4 and 8 weeks** | Gradient boosting classifier on current drought, recent rain, water balance and soil moisture | 87% better than each county's usual rate at 4 weeks (78% at 8); 15% better than assuming nothing changes; ranks counties that turn dry at 0.93 |
| **Frost risk by date, safe planting date** | Each county's 26 years of freeze dates | Safe dates set from 2000–2018 saw a later frost in 9.7% of 2019–2025 springs (goal: 10% or less) |
| **Satellite greenness** | Gradient boosting | 16–18% better than the county average one season ahead |
| **Daily weather, soil moisture, water balance, drought map (2026–2028)** | The normal for each date, starting from the Dec 31, 2025 conditions and fading at the rate the data shows | Soil moisture 69% better than plain normals in the first month, 39% in months 2–3; 30-day rain and water balance about 30% in the first month; single-day weather gains nothing, so it's just the normal |
| **Season weather, freeze dates, storms, insurance payouts (2026–2028)** | The county's typical season (insurance: 2016–2025 average) | Nothing beat the county average years ahead; the weather can't be known that far out |
| **Acres, irrigated share / soil** | Latest values / unchanged | These change slowly or not at all |

Crop numbers are **seasonal**: every day carries the expected yield of the season it belongs to, as known on that day. Before planting that's the trend; during the season it's that day's prediction; after harvest it's the final prediction. It never means "this much is harvested today".

### Pre-run, not hosted

Every prediction starts from the same point, the last day of data (December 31, 2025), so each one comes out the same no matter who asks. They're computed once and served as files, like the daily weather. That makes them instant and free, with no model server to keep awake. When new data arrives (the 2026 season), the notebooks re-run and the files are republished. A hosted model would only be needed for predictions personalized to a farmer's own uploaded data.

### How a forecast gets into the app

1. **Data.** `python3 pipeline/pull_all.py`, then `pipeline/derive.py` and `pipeline/build_app.py`, refresh everything in `data/national/` and the app's recorded files (see "How the data is stored").
2. **Notebooks**, in this order, using the kernel *Agrigine model (sklearn 1.6.1)* from `notebooks/.venv`. Each runs in a few minutes or less on an Apple Silicon Mac, training on all cores at once.
   1. `Agrigine_Forecasts.ipynb` tests the candidate models and writes 2026–2028 season forecasts to `notebooks/forecasts/`.
   2. `Agrigine_Daily_Predictions.ipynb` writes the day-by-day predictions for 2000–2025 to `agrigine/public/data/predict/`. Each year comes from a model that never saw it, so the past shows what the model would have said at the time.
   3. `Agrigine_2026_2028.ipynb` reads both and writes every layer for 2026–2028: `daily/2026.bin` to `2028.bin`, `predict/2026.bin` to `2028.bin`, and `predict/future.json`.
3. **The app reads them.**
   - `lib/data.ts` appends `future.json` to each county's series as it loads, so every season layer, chart and profile reads 2026–2028 like any other year. Predicted yields carry the status `p`.
   - `lib/daily.ts` loads the predicted daily files exactly like recorded ones. `lib/predict.ts` reads the prediction channels.
   - Layers built on predictions are entries in `lib/metrics.ts` marked `predicted: true`.
   - Any date after 2025 is labeled Predicted on the dial, in the key, in tooltips and in profiles.
4. **Publish.** `cd agrigine && npm run deploy`.

**To add a new forecast:**
1. **Build and test it** in a notebook against a simple baseline (the county average or the trend).
2. **Write it out:** as a new channel in `predict/<year>.bin` (add it to `CHANNELS` in `Agrigine_Daily_Predictions.ipynb`), or as season values in `future.json` (`Agrigine_2026_2028.ipynb`).
3. **Add a layer** in `lib/metrics.ts` with `predicted: true` that reads it with `predicted(t, '<channel>', c)`.
4. **Optionally show it** in the county profile (`components/profile/tabs.tsx`). Then rebuild and deploy.

### Training details

Everything needed to reproduce the models. Scores for all of them are in [BENCHMARKS.md](BENCHMARKS.md).

**Environment.** Apple M2 (8 cores, 16 GB), macOS 15.3.2. Python 3.11 in `notebooks/.venv` with NumPy 2.2.6 (on Apple Accelerate), scikit-learn 1.6.1, pandas 2.2.3, pyarrow, joblib, threadpoolctl, matplotlib. Kernel name *Agrigine model (sklearn 1.6.1)*. No GPU: the models are small, so moving data to the GPU costs more than it saves. Every fit runs in its own process (`joblib.Parallel`, `n_jobs = os.cpu_count()` = 8) held to one BLAS thread (`threadpool_limits(1)`), and large arrays are passed as arguments so joblib memory-maps them instead of copying. All random seeds are `random_state=0`, so a re-run gives the same numbers.

**Data.** 253 counties in California, Delaware, Iowa and Nebraska, 2000–2025, from the repo's `data/` folder. Yields: USDA NASS county yields, only rows with status *reported* (230 counties have any). Weather: NOAA ACIS daily. Soil moisture, air dryness, crop water demand: NASA POWER daily. Drought: U.S. Drought Monitor weekly maps (the map in effect each day). Greenness: NASA MODIS. Soil: NRCS SSURGO (available water storage to 100 cm, drought-prone share, crop productivity index). Missing values stay missing; no value is invented.

**Test protocol, shared by every model.** Rolling-origin backtest: each of the test years 2016–2025 is predicted by a model trained only on data that had finished before it. Scores are pooled over the ten years. A model is kept only where it beats a plain baseline; otherwise the baseline is what the app shows, and says so. The baseline is always the thing a user would otherwise rely on: the place's own average, the trend, the usual rate, or the normal.

**Data splits at a glance.**

| Model | Training set | Test set | Folds | What stops leakage |
|---|---|---|---|---|
| Season forecasts (h = 1, 2, 3) | Rows whose answer year ≤ Y − h, with an answer; fold skipped under 50 rows | Rows with answer year = Y, Y ∈ 2016…2025; skipped under 5 rows | 10 per target × horizon (390; 1,536 fits) | Inputs are values at origin T ≤ Y − h only; the expanding mean is through T |
| Day-by-day yield | Every 7th day of every season < Y, all counties with a target | Every day of season Y, Y ∈ 2016…2025 | 40 | The trailing trend uses only seasons before Y; normals for anomalies are 2000–2025 means (a known, minor leak, shared by all folds) |
| Drought chance (4, 8 wk) | Every 7th day from 2000-01-18 to Dec 31 of Y−1 minus the horizon (28 / 56 days) | Every day of Y, Y ∈ 2016…2025 | 20 | No training label window reaches into Y; the usual-rate baseline is computed from 2000–2015 only |
| Frost | Freeze dates 2000–2018 | Springs 2019–2025 | 1 | Fixed split |
| Fade | Normals and fade curves from 2000–2025 | 365 days after Dec 31 of 2015…2024 | 10 | Fade curves are pooled over the whole record (shared by all origins) |
| Farm models | The farm's other seasons | Each season in turn | n seasons | Leave-one-season-out |

**Every threshold, in one place.** Model kept over the place average only if skill ≥ 5% (`MIN_GAIN = 0.05`). Fold needs ≥ 50 training and ≥ 5 test rows. Trailing trend needs ≥ 6 reported seasons within the last 15. Forecast needs ≥ 5 past values. Heat day: Tmax ≥ 35 °C; hot night: Tmin ≥ 22 °C; freeze: Tmin ≤ 0 °C; GDD base 10 °C, cap 30 °C. Severe drought: D2+ on > 1% of the county. Drought label horizons 28 and 56 days. Safe planting: spring frost risk ≤ 10%. Loss (inspection-list test): yield ≤ −10% vs trend. Fade curve cut to 0 once autocorrelation < 0.05; lags to 400 days (160 weeks for DSCI). Normals smoothed ±7 days. Insurance causes under $1 dropped. Farm models need 3 / 5 / 8 seasons (ratio / trend / weather); ranges are q10–q90 (season forecasts) or ±1.28 × RMSE (farm models).

#### Season forecasts, 1–3 years ahead (`Agrigine_Forecasts.ipynb`)

| | |
|---|---|
| Targets | 13: corn, soybean, winter wheat and sorghum yield (bu/ac); May–Sep rain, average temperature, days at 35 °C+, growing degree days (base 10 °C, cap 30 °C); May–Sep mean DSCI and weeks with D2+ on more than 1% of the county; May–Sep root-zone soil moisture; peak NDVI; mean EVI. County-wide measures use one fixed May–September window for every county. |
| Rows | One per place (county, or county × crop) and origin year T, with the answer at T + h. Corn one year ahead: 4,661 rows with an answer. 39 training tables (13 targets × 3 horizons). |
| Inputs (21 for a crop target) | The target's last three values (T, T−1, T−2); six drivers at T and T−1 (May–Sep rain, temperature, heat days, DSCI, soil moisture, peak NDVI); the place's average of the target through T and how many years it rests on; the origin year; soil water storage and drought-prone share; crop productivity index (crop targets only); state as a category. Stored as float32. |
| Horizons | h = 1, 2, 3 (2026, 2027, 2028 from origin 2025). |
| Train / test split | For test year Y and horizon h, train on rows whose answer year ≤ Y − h (so no training answer is later than what the forecaster could know), test on rows with answer year = Y. A fold runs only with ≥ 50 training rows and ≥ 5 test rows. 1,536 fits in total, 67 s on 8 cores. |
| Candidate 1: place average | The place's expanding mean of the target through T (falls back to the training mean). The baseline. |
| Candidate 2: county trend | `Ridge(alpha=10)` on the answer year plus a one-hot of the county: one shared slope, one level per county. |
| Candidate 3: gradient boosting | `HistGradientBoostingRegressor(max_iter=250, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=30, l2_regularization=1.0, random_state=0)`; numeric inputs passed through unchanged (trees handle gaps natively); state ordinal-encoded and declared categorical. |
| Candidate 4: neural network | Numeric inputs: median imputation with missing-indicator columns, then standardized; state one-hot. `MLPRegressor(hidden_layer_sizes=(32, 16), alpha=2.0, max_iter=600, early_stopping=True, n_iter_no_change=20, random_state=0)` (ReLU, Adam, 10% of training rows held out internally for early stopping). The target is standardized too (`TransformedTargetRegressor`). |
| Score | MAE pooled over the ten test years. Skill = 1 − MAE / MAE(place average). |
| Selection | Per target and horizon, the lowest MAE among models with skill ≥ 5% (`MIN_GAIN = 0.05`); if none, the place average. |
| Range | The winner's 10th and 90th percentile test errors, added to the forecast (an 80% range). |
| Final fit | The winner is refit on every season through 2025 and run from origin 2025. Places with fewer than five past values get no forecast. |
| Output | `notebooks/forecasts/forecasts_2026_2028.csv`, `backtest_scores.csv`, `forecasts.json`, `forecast_models.joblib`. |

#### Season yield, day by day (`Agrigine_Daily_Predictions.ipynb`, section 2)

| | |
|---|---|
| Target | The season's NASS yield as a percentage above or below the county's **trailing trend**: a straight line through up to 15 earlier reported seasons (at least 6), so the trend is known before the season starts. County-seasons with a yield and a trend: corn 3,591, soybeans 3,152, winter wheat 1,074, sorghum 264. |
| Seasons | Corn May 1–Sep 30; soybeans May 1–Oct 31; sorghum Jun 1–Oct 31; winter wheat Sep 1 (year before) – Jun 30. |
| Inputs (23), on day d of the season | How far into the season d is; season-to-date rain, growing degree days, days at 35 °C+ and nights at 22 °C+, with rain and GDD also against their own 2000–2025 normal for that day of the season; last-30-day mean high and its departure from normal; 30-day rain departure; 30-day water balance and its departure; 30-day air dryness; soil moisture now, its departure, and its season-to-date mean; DSCI now and season-to-date mean; season-to-date weeks of D2+; soil water storage; drought-prone share; crop productivity index; state (categorical). Built as arrays `[feature, season, day, county]` (481 MB for the four crops). |
| Model | `HistGradientBoostingRegressor(loss='absolute_error', max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=2.0, random_state=0)` with **monotonic constraints**: season-to-date heat days, hot nights, 30-day high departure, air dryness, DSCI now, season-to-date DSCI and weeks of D2+ may only lower the prediction (`monotonic_cst = −1`), all other inputs unconstrained. Kept deliberately simple because all counties share one year's weather, so 26 seasons are only about 20 independent examples. |
| Centering | The model is trained on each season's distance from the training seasons' mean anomaly, so an ordinary season predicts the trend (0%) rather than whatever the training years happened to average. |
| Training sample | Every 7th day of each training season (days 7, 14, …), every county with a target. Testing uses every day. |
| Train / test split | Test year Y trained on seasons before Y: 40 folds (4 crops × 10 years), 10 s. The app's files use leave-one-year-out over all of 2000–2025 (each year by a model that never saw it), so dragging the dial through a past season shows what the model would have said at the time. |
| Baseline | The trend alone (a 0% anomaly). Skill = 1 − MAE(model) / MAE(trend), by day of season. |
| Also scored | The August 1 inspection list: the model's list (counties furthest below trend on Aug 1) versus the drought list (counties in D2+ on the last map before Aug 1), same length, judged by real losses caught (final yield ≥ 10% below trend). |
| Final models | One per crop, trained on all 26 seasons, saved to `notebooks/forecasts/daily/daily_models.joblib` with the input list. |

#### Chance of severe drought within 4 and 8 weeks (`Agrigine_Daily_Predictions.ipynb`, section 3)

| | |
|---|---|
| Target | 1 if any Drought Monitor map in the next 28 (or 56) days, starting the next day, shows D2 or worse on more than 1% of the county. |
| Inputs (15), on day d | DSCI now; D2+ share now; DSCI change over the last 28 days; 30-day rain departure from normal; 30-day water balance and its departure; soil moisture now and its departure; 30-day high departure; 30-day air dryness; sine and cosine of the day of year; soil water storage; drought-prone share; state (categorical). 9,862 days × 253 counties × 15 inputs (150 MB). |
| Model | `HistGradientBoostingClassifier(max_iter=250, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1.0, random_state=0)`; probabilities from `predict_proba`. |
| Training sample | Every 7th day from January 18, 2000 (two weeks of maps behind every row) up to the last day whose whole label window ends before the test year. |
| Train / test split | 20 folds (2 horizons × 10 test years), 25 s. For the app's files, leave-one-year-out with the weeks whose label window reaches into the held-out year also left out. |
| Baselines | The county's usual rate for that calendar month, computed from 2000–2015 only; and "same as now" (probability 1 if in D2+ today, else 0). |
| Score | Brier score (mean squared error of the probability), skill = 1 − Brier(model) / Brier(usual rate), and AUC; reported for all days and for days not yet in severe drought (the onsets). |
| Final models | One per horizon, trained on all years, saved in `daily_models.joblib`. |

#### Frost risk and typical weather (`Agrigine_Daily_Predictions.ipynb`, sections 4–5)

No fitted model. Spring risk on day d = share of 2000–2025 years whose last spring freeze (daily low ≤ 0 °C) fell on or after d (a spring with no freeze counts as no risk); fall risk = share whose first fall freeze fell on or before d. Safe planting date = first day at ≤ 10% spring risk. Tested by building the safe dates from 2000–2018 and counting 2019–2025 springs with a frost after them, on the 251 counties that freeze in most springs. Typical weather = 10th, 50th and 90th percentiles of the daily high and of 30-day rain for each county and calendar day, pooling the week either side.

#### Every layer for 2026–2028 (`Agrigine_2026_2028.ipynb`)

| Layer group | Rule |
|---|---|
| Daily measures (13 channels) | Normal for each county and calendar day = the 2000–2025 mean for that day, smoothed over ±7 days. Fade factor for lag L = correlation between a departure and the departure L days later, pooled over counties, forced non-increasing and cut to 0 once below 0.05 (lags up to 400). Predicted value = normal + (Dec 31, 2025 departure) × fade(L). Tested with origins Dec 31 of 2015–2024 over the following 365 days against the normal alone. |
| Weekly Drought Monitor map | DSCI fades from the Dec 30, 2025 value to the county's normal for that week of the year with the same method (lags to 160 weeks; half-life 30 weeks). The level shown is the level most often seen historically at that DSCI (10-point bins). 156 predicted weekly maps. |
| Chance of severe drought | Fades from the last 2025 prediction toward the county's usual rate for the month, at the rate measured from the label series. |
| Season yields | The Section 1 winners. When the winner is the county trend, the season is on trend (anomaly 0%) and the forecast is its trend; otherwise the anomaly is the forecast against the county's trailing trend. Status `p`. |
| Greenness | Peak NDVI and mean EVI from the Section 1 winners; other satellite fields the county mean / median. |
| Season weather, drought, freeze dates | County mean (median for drought level) over 2000–2025. |
| Storms | County mean count by type and mean crop damage per crop season, 2000–2025. |
| Insurance | Mean payout by cause and by month of loss over the 2016–2025 crop years; causes under $1 dropped. |
| Acres, irrigation, soil | Acres: mean of the last three reported seasons. Irrigated share and irrigated/non-irrigated yields: last value. Soil: unchanged. |
| Output | `agrigine/public/data/daily/2026–2028.bin`, `predict/2026–2028.bin`, `predict/future.json` (0.97 MB). |

#### Farm models (`agrigine/lib/farmmodel.ts`, in the browser)

| | |
|---|---|
| Season value | The farm's acre-weighted mean yield per crop and year from its uploaded records. |
| Models | *Follow the county*: ratio of the farm's yields to the county's over the same seasons (needs ≥ 3). *Your own trend*: least squares line on year (≥ 5). *Weather-adjusted*: least squares on year, season rain anomaly ÷ 10 and weeks of D2+, with ridge shrinkage 1.0 on the non-intercept terms (≥ 8). |
| Test | Leave-one-season-out: each season predicted by the model fitted to the farm's other seasons. Baseline: the mean of the other seasons. Skill = 1 − MAE / MAE(baseline). |
| Range | Prediction ± 1.28 × RMSE of the leave-one-out errors (80%). |
| Prediction | 2026–2028 from the county's forecast yield, rain anomaly (0, on normal) and drought weeks (county mean). |

### Limits

- **The 2026–2028 daily values are expected values, not weather forecasts.** Weather can't be known years ahead, and a predicted day's rain is that date's average, not a storm.
- **Day-by-day yields for corn, wheat and sorghum don't yet beat the trend line in testing.** All counties share one year's weather, so 26 seasons are only about 20 independent examples. Adding irrigation as an input is the next step.
- **Storms and insurance payouts for future seasons are averages.** Single storms can't be predicted.

## Tech stack

### Hosting

**Everything runs on free tiers, so hosting costs nothing.** There's no app server. The site is plain files, and the few moving parts are managed services.

- **The site: Cloudflare Pages.**
  - `next.config.ts` sets `output: "export"`, so `npm run build` pre-renders every page to plain HTML, JS and CSS in `agrigine/out/`. It also copies in the data files from `public/data/` (about 1.6 GB in 6,600 files for the whole country).
  - `npm run deploy` builds the site and uploads `out/` to the Pages project `agrigine` with `wrangler pages deploy`.
  - Deploys are direct uploads. Pushing to GitHub doesn't deploy anything; to publish a change, run the deploy command.
  - Cloudflare serves and caches the files from its edge network. Requests and bandwidth for static files are free and unlimited.
  - The free plan allows up to 20,000 files per deploy and 25 MiB per file. The largest files are the per-crop season files at 5.5 MB; `wrangler` uploads only files whose content changed, so a data refresh re-uploads what the refresh touched.
  - There are no Pages Functions and no server rendering. Pages that need account data, such as Profile and My farm data, load it in the browser after the page opens.
- **The MCP server: a Cloudflare Worker** (`agrigine/worker/`, deployed with `npm run deploy:mcp`). See *AI assistants (MCP)* below for what it does.
  - It stores no data of its own. It fetches small JSON files from the Pages site's `/data/api/` folder, which Cloudflare caches, and calls Supabase functions for account data. The `DATA_BASE_URL`, `SUPABASE_URL` and `SUPABASE_ANON_KEY` variables in `worker/wrangler.jsonc` say where (all public values).
  - It speaks MCP over plain HTTP (JSON-RPC, stateless), so it needs no sessions or storage.
  - The free tier allows 100,000 requests a day and 10 ms of CPU per request. That limit is why the data is split into small files.
- **Accounts: Supabase's hosted free tier**, with Postgres and Auth in the us-east-1 region.
  - The browser talks to Supabase directly, using the project URL and publishable key in `agrigine/lib/supabase.ts`. Both are public by design, because row-level security decides what each account can read and change.
  - Confirmation and password-reset emails link back to the site. Those return addresses are set in the Supabase dashboard under Authentication → URL Configuration, so update them there if the site moves.
  - Free projects pause after a week with no activity. Restore a paused project from the Supabase dashboard.
- **Satellite imagery: NASA GIBS.** The browser loads map tiles straight from NASA's servers, with no key and no cost. None of that traffic goes through our hosting.
- **Updating data or predictions:** re-run the pipeline (`pipeline/pull_all.py`, `derive.py`, `build_app.py`) or the notebooks, then `npm run deploy`. Nothing needs restarting.

### Backend

- **Accounts: Supabase** (Postgres + Auth). People sign in with email and password, and the browser talks to Supabase directly.
  - Row-level security means each account reaches only its own rows.
  - Tables:
    - `reports`: saved report settings
    - `report_shares`: read access for another account, with an end date the database enforces
    - `farm_records` and `farm_uploads`: a farmer's own field records, visible only to them
    - `farms` and `farm_models`: each farm's location and the models built for it, visible only to the owner
    - `templates`: saved block layouts, private or public; `views`: saved Explore views (name + URL parameters)
    - `item_shares`: a template or view shared with another account, with an optional end date
  - Sharing goes through `SECURITY DEFINER` functions that look up accounts by email (`share_report`, `share_item`) and list what was shared with you; public templates are listed by `public_templates`, which shows the author's display name, never their email.
  - The browser code is in `agrigine/lib/supabase.ts` and `agrigine/lib/account.ts`.
- **Data pipeline: Python** (`pipeline/`) pulls each source, derives the season table and writes every file described above. Every source is public with no account or key, so a fork can rebuild the dataset from nothing.
- **Predictions: Jupyter notebooks** (`notebooks/`) with scikit-learn, pre-run into files the app serves. No model runs in the browser or on a server.

### Frontend

A Next.js app in `agrigine/`. The top bar switches between Explore, Report and Predict; the profile button opens the account pages. Explore is open to everyone; Report and Predict ask you to sign in first, because what they make (reports, shares, farms and models) is saved to the account.

- **Explore (`/`):** a 3D globe (or flat map) over satellite imagery. All 3,109 counties are colored by any of about 60 layers. Click a county for its full profile (its detail files load on click), and use the date dial at the bottom to move day by day (each year's files load as the dial reaches them).
  - **Layers:** each layer is one entry in `lib/metrics.ts`, which says how to read its value, color it and format it.
  - **Shareable views:** the current view lives in the URL, so any view can be shared as a link.
  - **Filters:** pick a region (Corn Belt, Plains, South, Delta, West, Northeast) or any set of states; show only counties with a reported yield, severe drought, damaging storms, a long record or your farms; and build your own rules on any layer ("yield vs trend at most −10%" and "weeks in severe drought at least 4", for the crop, season and date on the dial). Rules and states are in the URL too (`?where=anom:le:-10|wk:ge:4&states=IA,NE`).
- **Reports (`/reports`):** build a report from blocks, preview it live, then print it to PDF or download its data as CSV.
  - **Blocks:** each block type is one entry in `components/report/blocks.tsx`, with its options, its view and its CSV rows.
  - **Chart builder:** a block that plots any variable against any other: one dot per season of each place, or one dot per county in the report's states for the focus season; colored by place, state or a third layer; as a scatter with a least-squares fit and correlation, as lines or bars by season, or as the average of the y variable in each key band of the x variable.
  - **Saving:** report settings are saved to your account when signed in (or in the browser), shared with other accounts for a set number of days, and downloadable as a file that rebuilds the same report.
- **Predict (`/predict`):** farmers set their farm's location (a county, or their phone's location) and build a simple model from their own yields: *follow the county*, *your own trend*, or *weather-adjusted* (drought weeks and rain). Each is tested by leaving out one season at a time against just using their average, then predicts their farm's yield for 2026–2028 from the county forecasts. The models are tiny, so they're fitted in the browser; only the results are saved. Below that, what's predicted for every county and how each prediction tested.
- **Library (`/library`):** everything an account keeps and everything shared with it, in three tabs. *Reports*: saved reports and ones shared with you. *Templates*: block layouts saved from the report builder ("Save as template"), templates shared with you, and public templates anyone can start from (`/reports?tpl=<id>`). *Views*: Explore views saved with a name from the "Save view" button (the layer, crop, date, filters, states and camera, which is the view's URL), rename, reopen, share. One share dialog serves all three: enter an email, pick how long (reports always end; templates and views may have no end date), see who has it, stop a share. Templates can also be made public.
- **Profile (`/account`)** and **My farm data (`/data`):** sign in, saved and shared reports, personal keys for AI assistants, and the farmer's own records.

### AI assistants (MCP)

Agrigine is also usable from an AI assistant. The MCP server (`agrigine/worker/`) gives Claude Code, Claude Desktop or any MCP client fourteen tools:

| Tools | Needs | Use |
|---|---|---|
| `find_places`, `get_county_season`, `get_county_history`, `get_daily_weather`, `rank_counties` | nothing | Ask about any county, crop, season or date; rank a state's counties |
| `my_farms`, `my_records`, `my_reports`, `get_report`, `my_templates` | a personal key | Your farms and models, field records, saved reports (one in full with `get_report`) and templates |
| `create_report`, `save_report`, `save_template`, `share_item` | a key allowed to write | Build a report in your account (opens in the report builder), change a saved one (title, places, years, blocks), save a template, share any of them with another account by email |

Set-up: Profile → *AI assistants* → *Create key* (tick "can create reports and templates, and share them" if you want the write tools) → run the command it shows, which is `claude mcp add --transport http agrigine <server URL> --header "Authorization: Bearer agk_…"`. Without a key the public tools still work. Keys are shown once and stored only as a hash; you can see when each was last used and revoke it. No key can delete anything, change farm records, or read another account. How it works inside is in [ARCHITECTURE.md](ARCHITECTURE.md) → *The MCP server*.

Satellite imagery is NASA's, through GIBS, and free with no key: Blue Marble when zoomed out, Landsat 30 m composites up close, and an optional MODIS photo of the date on the dial. Charts are hand-written SVG, with no chart library. All styles live in one CSS file with color tokens for light and dark mode, and chart colors are checked for colorblind safety.

To run it:

```bash
cd agrigine && npm install && npm run dev     # local development
npm run deploy                                # publish to Cloudflare Pages (after npx wrangler login)
```

### Frameworks and libraries

| Name | Used for |
|---|---|
| **Next.js 16** (App Router) | Pages, routing and serving files. Each page keeps its state when you switch tabs. |
| **React 19** | UI components |
| **TypeScript 5** | Type-checked front-end code |
| **deck.gl 9.4** | The WebGL globe and map: county shapes, 3D heights, satellite tiles, labels |
| **NASA GIBS** | Satellite map tiles: Blue Marble, Landsat WELD, MODIS daily true color |
| **Cloudflare Pages** and **Workers** | Free hosting for the site and the MCP server; deployed with `wrangler` |
| **topojson-client**, **world-atlas**, **us-atlas** | Country and state outlines |
| **Google Fonts** via `next/font` | Big Shoulders for titles, Public Sans for text |
| **ESLint 9** | Code checks |
| **Python 3.11+** with **pandas**, **numpy**, **pyarrow**, **requests**, **geopandas** | The data pipeline: streaming the public sources, the season table, and the app's files |
| **scikit-learn 1.6.1**, **joblib**, **Jupyter** | The prediction notebooks: gradient boosting, the neural network and trend models, trained in parallel on all cores |
| **Supabase** | Sign-in and the account database (saved reports, shares, farm records) |

## Hackathon origins

<details>
<summary><b>The DSU Data to Harvest submission</b> (click to expand)</summary>

These results were computed on the hackathon's four-state dataset (California, Delaware, Iowa, Nebraska; 253 counties). Every direction in the hackathon brief, what the app does for it, and its held-out check. The checks are computed by `notebooks/directions_check.py`, which writes [notebooks/directions_check.md](notebooks/directions_check.md); the model checks are in [BENCHMARKS.md](BENCHMARKS.md).

| Direction | In the app | Check on unseen years |
|---|---|---|
| **Crop Loss Early Warning** | Set the date to August 1, color the map by *Expected season yield*; the county profile gives the reasons | D2+ list on the last map before Aug 1 catches 49% of corn and 38% of soybean losses over 2000–2025 (precision 40% / 37%). The model's list, same length, beats it on 2016–2025: 36% vs 33% corn, 43% vs 40% soybeans |
| **Drought Assistance Targeting** | County profile and the *Drought report card* template; the 4- and 8-week severe-drought chance as the trigger | A 2000–2015 drought ranking predicts 2016–2025 drought weeks (Spearman ρ 0.63, 224 counties) but not which counties lose most (ρ −0.16), so the trigger is current conditions: the drought-chance model scores AUC 0.93 on onsets |
| **Heat-Stress Advisory** | *Days ≥ 35 °C*, *Hot nights*, *Flowering heat* layers; the in-season yield model warns on heat and drought together | Rule chosen on 2000–2018, checked on 2019–2025: heat days ≥ 7 hits 62% of losses with 17% false alarms; heat + ≥ 2 weeks D2+ hits 78% with 33%; the two tie net, so heat alone is not enough |
| **Soil and Crop Resilience** | *Soil water storage* and *Drought-prone soil* layers; Soil and land report block | Drought seasons, IA + NE corn: high-storage counties lost 2.8 points *more* than low-storage (90% range −4.1 to −1.5, 1,640 county-seasons). An honest "no protective effect at county level", confounded by irrigation and 2012 |
| **Grain Supply Outlook** | *Production* layer; 1–3 year yield forecasts with 80% ranges; state totals in reports | Iowa corn, 43 counties reporting every year: trend-only estimate with a range from past trend errors held the real value in 7 of 10 years, 2016–2025. The county forecasts test corn trend at +41% over the place average |
| **Frost-Safe Planting Calendar** | *Frost risk* layer by date; safe planting date in the profile and the date dial | Dates built on 2000–2018 saw a later frost in 9.7% of 2019–2025 springs (goal ≤ 10%), 251 counties |
| **Drought Category Reality Check** | *Worst drought level* and *Weeks in severe drought* layers, by state and crop in reports | Level × state × crop table from 2000–2012 predicts 2013–2025 within 2.5 points on average; Nebraska's cells all within 4.3, Iowa's D3/D4 cells miss by 8–17 because 2012 dominates. Recommendation in `directions_check.md` §7 |
| **AgriAdvisor** | The MCP server (`agrigine/worker/`): five functions an AI assistant calls, each returning the rows behind the answer | Hand-checked questions below |

Hand-checked questions for AgriAdvisor (answers from the four-state master table):

| Question | Function | Answer |
|---|---|---|
| What was Polk County, Iowa's corn yield in 2012? | `get_county_season` | 149.1 bu/ac, 15.5% below normal; worst drought level D3, 11 weeks in D2+ |
| Which was Story County, Iowa's worst corn year? | `get_county_history` | 2013: 137.2 bu/ac, 24.2% below normal |
| Which Iowa counties had the most weeks of severe drought in 2012? | `rank_counties` | Lee, Davis and Appanoose, 13 weeks each |
| Which Nebraska county had the best soybean yields in 2016–2025? | `rank_counties` | Phelps County, 68.8 bu/ac on average |
| How many years of corn yields does Kent County, Delaware have? | `get_county_history` | All 26, averaging 154.6 bu/ac |
| Will it rain in Polk County next week? | — | The data can't answer that: it ends December 31, 2025, and the 2026–2028 values are typical-season predictions, not a forecast |
| What was the tomato yield in Fresno County? | — | The data can't answer that: it covers corn, soybeans, winter wheat and sorghum only |
| Which field on my farm should I plant first? | — | The data can't answer that: it is county-level; a farmer's own records in Predict are the closest it gets |

</details>
