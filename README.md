# Agrigine

An open-source research tool for county farm data that farmers can use too. Agrigine puts 26 years (2000–2025) of crop, weather, drought, soil, satellite, storm and crop-insurance data for **every county in the lower 48 states** on a 3D globe, for corn, soybeans, winter wheat, grain sorghum, cotton and rice. Click a county to see its full profile, or build a report to print or export. Every source is public and needs no account or API key, so anyone can rebuild the whole dataset.

> **Urgent to-do: the MODIS satellite pull.** Greenness (NDVI/EVI) is the one data source not yet pulled for the whole country: 148 of 3,109 counties are done. It is slow because NASA's ORNL API answers ~186,000 small requests at its own pace (about 4 days with 24 workers), so run it on a machine that can stay on: `python3 pipeline/modis.py --workers 24` (resumable, shows a progress bar), or on a server over ssh with `pipeline/remote_modis.sh` (see [pipeline/README.md](pipeline/README.md)). Until it lands, the greenness layers are empty and the Eta (satellite) model family waits.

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
├── models/                           # the predictive models; see "Predictive modeling" and models/PLAN.md
│   ├── PLAN.md                       # the eight families, every model, the build order, Pantheon
│   ├── common/                       # data loaders, feature blocks, the backtest, metrics, registry, trend fits, app writers
│   ├── alpha_yield/ … theta_farm/    # one folder per family, one per model: model.py, run.py, README (the card)
│   ├── pantheon/                     # the agent (planned)
│   └── outputs/                      # forecasts, backtests, cards and run history (parquet gitignored; cards tracked)
├── notebooks/                        # the hackathon-era notebooks (four-state data), kept for history
│   ├── BENCHMARKS_hackathon.md       # the four-state scores, verbatim, never used by the app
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
│   │   ├── predict.ts                # the model cards (predict/index.json) and the predicted-season readers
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
│   │   ├── season/                   # common.bin + one <crop>.bin per crop: [field][county][year] int16, 2000–2028 (2026–2028 predicted, status p)
│   │   ├── drought/<year>.bin        # the year's weekly Drought Monitor maps for every county
│   │   ├── storms/<year>.json        # the year's storm reports by county
│   │   ├── county/<fips>.json        # one county's storm reports, insurance rows, weekly drought
│   │   ├── county/<fips>.daily.bin   # one county's daily weather, every channel, 2000–2025
│   │   ├── daily/<year>/<channel>.bin  # one channel for every county, one year (what the map colors by)
│   │   ├── daily/normals.bin         # 2000–2025 averages by calendar day
│   │   ├── predict/index.json        # the model cards and the serving table (build_app.py --with-predictions)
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

Every prediction in the app comes from [`models/`](models/): eight model families named by Greek letters, each with specialist models and, later, an experimental *Alpha* model that tries to learn the whole family at once, plus Pantheon, the agent that will call them. The plan, family by family and step by step, is [models/PLAN.md](models/PLAN.md). Every score is in [BENCHMARKS.md](BENCHMARKS.md), generated from the model cards, with each earlier run of a model kept and compared (*vs previous*, *vs first*). The four-state hackathon scores are kept separately in [notebooks/BENCHMARKS_hackathon.md](notebooks/BENCHMARKS_hackathon.md) and are not used anywhere.

| Family | Covers | Built so far |
|---|---|---|
| Alpha | Crop yield | Alpha Beta (trend, 1–3 seasons), Alpha Gamma (yield range) |
| Beta | Land use | Beta Beta (planted acres), Beta Gamma (harvest ratio, production) |
| Gamma | Season weather | Gamma Beta (season temperature), Gamma Gamma (rain distribution) |
| Delta | Drought and water | next: Delta Beta, the 4- and 8-week drought chance |
| Epsilon | Frost and planting | Epsilon Alpha (freeze dates, safe planting) |
| Zeta | Risk and loss | planned |
| Eta | Satellite | waiting for the MODIS pull |
| Theta | Your farm | the browser farm models (below); Theta Alpha planned |

### The rule

A model is used only where it beats a named baseline on years it never saw. Every model is tested the same way (`models/common/backtest.py`): a **rolling-origin backtest** over the test years 2016–2025, where the model for test year Y and horizon h is fitted on rows whose answer year is ≤ Y − h, and scored on the rows whose answer year is Y; scores are pooled over the ten years, and reported by climate region too. *Skill* = 1 − error(model) ÷ error(baseline). A model **serves** the app only where skill ≥ 5% (`MIN_GAIN = 0.05` in `models/common/metrics.py`); elsewhere the baseline is shown and labeled as such. A challenger replaces a simpler candidate only by the same 5%. The baseline is always what a user would otherwise rely on: the county's own average, last year's value, the flat 26-year mean, the county's own quantiles.

### What is predicted today

Step 1 of the plan, *the annual engine*: the season-level fields of 2026–2028 for every county and crop. Horizon h = 1, 2, 3 seasons from the records' end (2025). Full tables, per crop and horizon, are in each model's README and in BENCHMARKS.md.

| Model | Predicts | Method | Baseline | National result, one season ahead | Serves |
|---|---|---|---|---|---|
| [Alpha Beta](models/alpha_yield/alpha_beta_yield_trend/) (Y1) | Yield per acre, 1–3 seasons | Trailing linear trend through the county's last 15 reported seasons (≥ 6), extended h years. A Huber line with its slope shrunk toward the state's never beat it by 5%. | County expanding mean | corn +35%, soybeans +34%, rice +33%, wheat +13%, cotton +11%, sorghum −4% | The trend; the county mean for sorghum |
| [Alpha Gamma](models/alpha_yield/alpha_gamma_yield_range/) (Y2) | The 8-in-10 yield range (q10, q90 as % of the trend) | Quantile LightGBM (α = 0.1, 0.9) on county volatility, irrigation, soil, region, horizon; the band widened by conformal calibration on the latest known year | The county's own empirical q10/q90 | corn +5% (coverage 0.79), cotton +5%; others within ±3% | The model for corn and cotton at h = 1; the county's quantiles elsewhere |
| [Beta Beta](models/beta_land/beta_beta_planted_acres/) (L1) | Planted acres | Ridge regression on the change in log acres (last two changes, crop mix, the state's change, yield anomaly, drought, irrigation). A LightGBM challenger never won by 5%. | Last reported value | corn +8%, soybeans +7%, sorghum +6%; rice +22% three seasons out; wheat and cotton 0 | The model where it clears 5%; the last value elsewhere |
| [Beta Gamma](models/beta_land/beta_gamma_harvest_production/) (L2) | Harvest ratio (harvested ÷ planted); production = yield × harvested acres | LightGBM on the logit of the ratio from the season's drought and weather, irrigation and the county's mean ratio | The county's mean ratio | +33% corn, +47% soybeans, +9% wheat, +32% sorghum, +33% cotton, +50% rice (at season end) | The model at season end; the county's mean ratio for 2026–2028, whose weather is unknown |
| [Gamma Beta](models/gamma_climate/gamma_beta_season_temperature/) (C1) | Season mean temperature, GDD, hot nights, heat days per crop window | Per-county linear warming trend (OLS; Poisson for counts) with the slope shrunk toward the climate region's median (k = 48 won nearly everywhere) | The flat 2000–2025 mean, which is biased cold by 0.3–0.6 °C and 45–135 GDD | temperature +6–14%, GDD +8–16%, hot nights +7–23%; heat days lose at every horizon | The trend for temperature, GDD and hot nights (not cotton's temperature); the flat mean for heat days |
| [Gamma Gamma](models/gamma_climate/gamma_gamma_rain_distribution/) (C2) | Season rain as p10 / p50 / p90 | The county's empirical quantiles, pooled with its 4 nearest counties under 20 seasons; a conformal quantile LightGBM challenger scored for the record | The county's own quantiles | 0 to +1% (rain has no year-to-year memory: detrended lag-1 autocorrelation within ±0.1 of zero); the challenger −7 to −27% | The distribution, labeled *typical* |
| [Epsilon Alpha](models/epsilon_frost/epsilon_alpha_freeze_dates/) (F1) | Last spring and first fall freeze (q10/q50/q90), safe planting date, frost-free days | The county's quantiles shifted by a shrunk linear trend; a conformal quantile LightGBM with the year as an input as the challenger | The county's flat quantiles | both lose (−2 to −10%), although the fall freeze drifts later by 3 days per decade in 81% of counties: the year-to-year spread (sd 11 days) swamps it | The flat quantiles; the safe date is the spring q90 (it misses 13% of springs, not 10%) |

What no model claims yet is the county's typical season, labeled as such: drought summary, derived weather, storms and insurance payouts (2000–2025 means), irrigation (last value), monthly weather (means). The day-by-day layers past 2025 show the normal for the date; the daily channels, the weekly drought map and the drought chance for 2026–2028 are steps 2 and 4 of the plan (Delta family), the in-season yield nowcast and loss warning step 3 (Alpha Delta, Alpha Epsilon).

Crop numbers stay **seasonal**: a predicted day carries the expected yield of the season it belongs to, with its range, never "this much is harvested today".

### How a model reaches the app

1. `python -m models.<family>.<model>.run` backtests the candidates, fits the final model, and writes `models/outputs/<model>/forecast.parquet`, `backtest.parquet`, `scores.json` and the model card `card.json`; every run is also appended to `models/outputs/history/<model>/`.
2. `python -m models.common.registry` merges the cards into `models/outputs/registry.json` with the serving table (per working id, target and horizon: model or baseline); `--benchmarks > BENCHMARKS.md` regenerates the benchmarks with the run-to-run comparison.
3. `python3 pipeline/build_app.py --with-predictions` calls `models/common/outputs.py`, which turns the served forecasts into the app's own formats: three more years in `season/<crop>.bin` (status letter `p`, with the yield range `yl`/`yh` and the rain range `rl`/`rh`), in `season/common.bin` (freeze medians, safe planting date `sp`, frost-free days `fd`, typical monthly weather) and in the `api/` files the MCP server reads; and `predict/index.json`, the model cards and the serving table for the Predict page.
4. The app reads them like any other year: `lib/daily.ts` runs the dial to 2028; `lib/data.ts` decodes the ranges; `lib/predict.ts` reads the cards; the county profile's *Predictions for this season* and the Predict page show what served and how it tested; any date after 2025 is labeled Predicted.
5. `cd agrigine && npm run deploy`.

**To add a model:** a folder under its family with `model.py` (fit/predict and the baseline), `run.py` (the backtest through `models/common/backtest.py`, the forecasts, the card through `models/common/registry.save`), and a README with the result table; then a writer in `models/common/outputs.py` if it adds a field, a field in `pipeline/build_app.py`'s tables, and a reader in the app.

### Training details

**Environment.** Apple M2 (8 cores, 16 GB), macOS 15.3.2, Python 3.11 in `notebooks/.venv`: LightGBM 4.7, scikit-learn 1.6.1, NumPy 2.2.6, pandas 2.2.3, pyarrow (`models/requirements.txt`). `random_state = 0` everywhere; a re-run gives the same numbers. Every model fits in seconds to a few minutes; step 1 as a whole in about 15 minutes.

**Data.** The national tables in `data/national/` (see *Data sources*), read through `models/common/data.py`: the season table (county × crop × year, 203,892 rows), NASS by practice, SSURGO soil, freeze dates, monthly weather, weekly drought, insurance, storms, and the daily channels as memory-mapped `[day × county]` arrays. Six crops, 2000–2025. Missing values stay missing.

**Shared feature blocks** (`models/common/blocks.py`, cached as parquet): **S** place (lat, lon, climate region, soil water, drought-prone share, NCCPI), **L** history (trailing trend level and slope through the origin, seasons count, expanding mean, volatility, state median slope; window 15, ≥ 6 points), **U** land use (acres, harvest ratio, irrigated share, irrigated and dryland yields, crop mix), **C/W/D** the season's climate, weather and drought fields, plus the daily cubes for the in-season models. Every block is computed through the origin year only, so no training row sees its answer year.

**Every threshold, in one place.** Model over baseline and challenger over candidate: skill ≥ 5%. Fold needs ≥ 50 training and ≥ 5 test rows. Trailing trend: last 15 reported seasons, ≥ 6 (else the state slope through the county's mean). Alpha Gamma: LightGBM `num_leaves 15, min_data_in_leaf 100, learning_rate 0.05, 400 trees, reg_lambda 1, subsample 0.8, colsample 0.9`; the band widened by the 80% quantile of max(lo − y, y − hi) on the latest known year; county quantiles need ≥ 5 seasons. Beta Beta: `Ridge(alpha=1)` on median-filled features; challenger LightGBM L1, 300 trees. Beta Gamma: LightGBM L2, 15 leaves, 100 per leaf, 300 trees; ratio clipped to [0.01, 0.99] before the logit; abandonment = a season ending under 0.8. Gamma Beta: slope shrinkage w = n/(n + k), k ∈ {0, 6, 12, 24, 48} chosen on horizon 1; Poisson trend by 25 Newton steps, step clipped to ±0.2. Gamma Gamma: 4 nearest counties pooled under 20 seasons. Epsilon Alpha: k ∈ {6, 12, 24, 48, ∞}; neighbors pooled under 8 seasons; safe date = spring q90, frost-free days = fall q10 − spring q90. Season windows: corn May 1–Sep 30, soybeans May 1–Oct 31, sorghum Jun 1–Oct 31, winter wheat Sep 1–Jun 30 (the year before), cotton Apr 15–Oct 31, rice Apr 1–Sep 30; GDD base/cap 10/30 °C (sorghum 10/38, wheat 0/26, cotton 15.6/35, rice 10/35); heat day Tmax ≥ 35 °C (sorghum 38, wheat 26, rice 35, cotton 35); hot night Tmin ≥ 22 °C; freeze Tmin ≤ 0 °C; severe drought D2+ on > 1% of the county.

#### Farm models (`agrigine/lib/farmmodel.ts`, in the browser)

| | |
|---|---|
| Season value | The farm's acre-weighted mean yield per crop and year from its uploaded records. |
| Models | *Follow the county*: ratio of the farm's yields to the county's over the same seasons (needs ≥ 3). *Your own trend*: least squares line on year (≥ 5). *Weather-adjusted*: least squares on year, season rain anomaly ÷ 10 and weeks of D2+, with ridge shrinkage 1.0 on the non-intercept terms (≥ 8). |
| Test | Leave-one-season-out: each season predicted by the model fitted to the farm's other seasons. Baseline: the mean of the other seasons. Skill = 1 − MAE / MAE(baseline). |
| Range | Prediction ± 1.28 × RMSE of the leave-one-out errors (80%). |
| Prediction | 2026–2028 from the county's served yield (Alpha Beta), rain anomaly (0, typical) and drought weeks (the county's mean). |

### Limits

- **2026–2028 is the expected season, not a weather forecast.** Weather years ahead cannot be known; rain is a range, temperature is on its trend, drought and storms are the county's typical season.
- **The ranges are honest but wide.** The 8-in-10 yield band is ±10–20% for corn; the safe planting date misses about one spring in eight.
- **Day-by-day layers past 2025 are the normal for the date** until the Delta family's models land.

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
