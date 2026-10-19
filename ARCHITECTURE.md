# Agrigine architecture

## Why the app is shaped like this

Agrigine answers one question for a farmer, insurer or researcher: *what is happening to crops in this county, on this day, and what is likely next?* Three choices follow from that and explain most of the design.

1. **The data is static files, split by what a screen needs.** 3,109 counties × 26 years × 60 layers plus daily weather is ~1.6 GB, so it is not shipped whole: a small index and the outlines load first (~10 MB), then one crop's seasons, one daily channel for the year on the dial, and one county's detail when its profile opens. There is still no database query path and no API server: the browser fetches files from a CDN and computes every layer, chart and profile itself. Every source behind those files is public and needs no account or key, so anyone can rebuild them.
2. **Predictions are pre-run, not hosted.** Every forecast starts from the same fixed point (the last day of data) and is the same for everyone, so it is computed once by the models in `models/` and served as files, exactly like the historical data. No model server, no cold starts, no GPU bill.
3. **Only the personal parts need a backend.** Accounts, saved reports, shares and a farmer's own field records are the only state that differs per person. That goes to a managed Postgres (Supabase) with row-level security, reached directly from the browser. Farm models are tiny (a handful of coefficients), so even those are fitted in the browser and only their results are saved.

The result is a static site plus two free managed services, with the heavy work (data pulls, model training) done offline in Python.

```
                 offline, when data changes                      at run time
┌──────────────────────────────┐   ┌──────────────────────────┐   ┌──────────────────────────────┐
│ pipeline/ (Python pulls)     │──▶│ public/data/ (static     │──▶│ Browser: Next.js static site │
│ notebooks/ (model training)  │   │ files on Cloudflare Pages)│   │  computes layers, charts,    │
└──────────────────────────────┘   └─────────────┬────────────┘   │  profiles, farm models       │
                                                 │                └──────┬────────────────┬──────┘
                                   ┌─────────────▼────────────┐          │                │
                                   │ Cloudflare Worker (MCP)  │   ┌──────▼──────┐  ┌──────▼──────┐
                                   │ for AI assistants        │   │ Supabase    │  │ NASA GIBS   │
                                   └──────────────────────────┘   │ auth + DB   │  │ map tiles   │
                                                                  └─────────────┘  └─────────────┘
```

---

## Frontend

### Structure

A Next.js 16 app in `agrigine/`, exported as static files (`output: "export"`). There is no server rendering of data: pages are shells that load everything in the browser.

| Folder | What lives there |
|---|---|
| `app/` | One route per page: `/` Explore, `/reports`, `/predict`, `/account`, `/data`. Each is a thin server component that renders the top bar and a client loader. `globals.css` holds every style, as design tokens (colors, type, spacing) with light and dark mode. |
| `components/` | Explore: `Explorer`, `GlobeMap`, `LayersPanel`, `Timeline`, `SearchBox`, `profile/` (county profile tabs). `report/`: the builder, the block registry and the print charts. `predict/`: the farm-model builder. `account/`: sign-in, profile, farm data upload, and the `RequireSignIn` gate. |
| `lib/` | Everything that is not UI. `data.ts` loads the bundle; `daily.ts` the day files; `metrics.ts` is the catalog of ~60 layers (how to read, bin, color and format each); `compute.ts` derived values; `state.ts` the Explore state and its URL encoding; `predict.ts`, `farmmodel.ts`, `farms.ts` prediction readers and farm models; `account.ts`, `supabase.ts` the backend client; `report/` the report spec, places, CSV and storage. |
| `public/data/` | The data the browser downloads, split into an index, outlines, per-crop season binaries, per-year daily channels and drought maps, and per-county detail (see Backend). Not in git; built by `pipeline/build_app.py`. |

**How a layer works.** Every layer is one entry in `lib/metrics.ts`: a `get(county, crop, yearIndex, dayContext)` function, a `bins(crop)` function that returns the key (cut points and colors), and `format`/`short` for labels. The globe, the key, the hover card, the profile charts, the report blocks and the MCP server all read the same entry, so adding a layer is adding one object. Layers marked `predicted: true` read prediction channels instead of records.

**How state works.** Explore's state (layer, crop, date, filters, camera, 3D, shown farm models) lives in one reducer in `lib/state.ts` and is mirrored into the URL, so any view is a shareable link and the back button works. The three pages are kept mounted when switching tabs, so coming back to Explore doesn't reload the globe.

### Libraries

| Library | Role |
|---|---|
| **Next.js 16** (App Router), **React 19**, **TypeScript 5** | Routing, components, types. Static export only. |
| **deck.gl 9.4** (`core`, `layers`, `geo-layers`, `react`) | The WebGL globe and map (see the next section). |
| **@supabase/supabase-js** | Sign-in and the account database, called straight from the browser. |
| **topojson-client**, **world-atlas**, **us-atlas** | Country and state outlines for the globe. |
| **Google Fonts** via `next/font` | Big Shoulders (titles), Public Sans (text). |
| No chart library, no CSS framework, no state library | Charts are hand-written SVG so they print cleanly and stay under 10 KB; styles are one CSS file; state is a reducer plus the URL. |

### Features

- **Explore:** ~60 county layers (crops, drought, weather, storms, land and water, satellite) over a 3D globe or flat map; a date dial that moves day by day from 2000 through 2028; a filtering key (click bands to show only matching counties); typed dates; county search; a hover card; the county profile with tabs (season, this day, drought, weather, storms, insurance, land, records, farm models); farm pins with the shown model's value; every view encoded in the URL.
- **Report:** build a report from blocks (season at a glance, side by side, over the years, day by day, drought history, insurance, storms, soil and land, map, my farm models, notes); each block has chart choices (table, strip, line, bars, pie) and runs through the predicted seasons with those marked; live preview; print to PDF; CSV export with a status column; settings file that rebuilds the report; save to the account; share with another account for 7, 30 or 90 days.
- **Predict:** set a farm's location (county or device location), upload field records as CSV, build a model from the farm's own yields, see how it tested, save it, and then see its predictions in Explore and in reports. Below that, what is predicted for every county and how each prediction scored.
- **Account:** email and password sign-in, profile, saved and shared reports, farm data upload with validation against a template, download or delete everything.

---

## The globe

The map is the part people compare to Google Earth. It is built from deck.gl primitives, with no map SDK and no key.

**Projection and views.** `GlobeView` renders the earth as a true sphere in WebGL; zooming in past the point where curvature stops mattering, the same layers are drawn in a flat `MapView` (Web Mercator). Both views take the same layer list, so there is one rendering path. The camera (longitude, latitude, zoom, pitch, bearing) is part of the URL state and animates between views with deck.gl's transition interpolator.

**Imagery.** Satellite tiles come from NASA's Global Imagery Browse Services (GIBS), which are public domain and need no key, through a `TileLayer` that hands each tile to a `BitmapLayer`:

- **Blue Marble Next Generation** when zoomed out: a cloud-free composite, so the globe looks like the familiar "marble".
- **Landsat WELD** annual true-color composites up close (30 m), which show fields and towns.
- **MODIS Terra true color for the exact date on the dial**, as an optional layer. This is a real photo of that day, clouds included, so a drought summer or a flood is visible as it was.

GIBS serves tiles in the Google Maps–compatible tiling scheme, which is why zoom levels and `{z}/{y}/{x}` URLs line up with deck.gl's tile layer without conversion.

**Counties.** County shapes are polygons in the data bundle (simplified to ~25 KB per state). They are drawn as a `SolidPolygonLayer` colored by the current layer's key, and in 3D mode as an extruded `PolygonLayer` whose height follows the same key bands, so color and height always agree. Outlines (`GeoJsonLayer`, `PathLayer`) come from the TopoJSON atlases. Cities are a `ScatterplotLayer` plus a `TextLayer`; farm pins are the same with labels. A `LightingEffect` (ambient plus a camera-attached light) shades the extrusions so heights read at any angle.

**Interaction.** deck.gl's picking gives the county under the cursor on every frame; the hover card is a plain DOM element positioned next to the cursor, so it styles like the rest of the app and prints nothing. Clicking a county opens its profile. Reduced-motion preferences turn transitions off.

**Why deck.gl and not Google Maps / Mapbox / Cesium.** No key, no per-load pricing, no vendor styles; the globe view ships in the core library; and because layers are plain data arrays, re-coloring 300 counties for a new date is a buffer update, not a re-render, which is what makes dragging the date dial smooth.

---

## Backend

There is no application server. "Backend" here means the data pipeline, the files it produces, and the two managed services.

### Structure

| Part | Where | What it does |
|---|---|---|
| **Data pipeline** | `pipeline/` (Python) | One puller per public source (Census, NOAA nClimGrid-Daily, Drought Monitor, NASS bulk file, Soil Data Access, RMA, Storm Events, NASA POWER, MODIS via ORNL), each writing one parquet table under `data/national/` and resumable; `derive.py` builds the season table; `build_app.py` writes the app's files. No account or key anywhere. |
| **Static data** | `agrigine/public/data/` | `index.json` (counties, cities, states, file layouts); `geo.json`; `season/common.bin` and `season/<crop>.bin` (int16 `[field][county][year]`); `daily/<year>/<channel>.bin` (int16 `[county][day]`); `drought/<year>.bin`; `storms/<year>.json`; `county/<fips>.json` and `county/<fips>.daily.bin`; `api/` for the MCP server. |
| **MCP server** | `agrigine/worker/` (TypeScript on Cloudflare Workers) | Lets AI assistants use Agrigine over the Model Context Protocol: fourteen tools, five on the public data, five that read a person's own account with a personal key, four that create and change reports and templates and share them with a key allowed to write. Stateless JSON-RPC over HTTP. See *The MCP server* below. |
| **Accounts** | Supabase (Postgres + Auth), client in `agrigine/lib/account.ts` and `lib/supabase.ts` | Tables `reports`, `report_shares`, `templates`, `views`, `item_shares`, `farm_records`, `farm_uploads`, `farms`, `farm_models`, `mcp_keys`. Row-level security limits every table to its owner (public templates are readable by all); sharing and the MCP account tools go through `SECURITY DEFINER` functions that look up accounts by email or a key's hash and enforce end dates. |

### Libraries

| Library | Role |
|---|---|
| **Python 3.11+**, **pandas**, **numpy**, **pyarrow** | The pipeline: reading APIs and CSVs, joins, derived measures (growing degree days, water balance, drought weeks), writing JSON and binary files. |
| **scikit-learn 1.6.1**, **joblib**, **Jupyter** | Model training and evaluation (see Predictive modeling). |
| **Cloudflare Workers runtime** + **wrangler** | The MCP server and deployment of both the Worker and the Pages site. |
| **Supabase** (Postgres, GoTrue auth, PostgREST) | Accounts and per-user data, with SQL policies as the authorization layer. |

### Features

- Reproducible data: one command rebuilds every file from public sources, and the built files are committed so a clone works without pulling.
- Compact formats: int16 with a per-field scale everywhere, so one daily channel for all 3,109 counties for a year is 2.3 MB and one crop's 34 season fields for every county is 5.5 MB.
- Authorization in the database, not in app code: a browser can only ever read and write its own rows, whatever the client does.
- An AI-readable interface: the same data, served to assistants through MCP without any extra infrastructure.

---

## The MCP server

The Model Context Protocol is how AI assistants (Claude Code, Claude Desktop, and any MCP client) call tools in another program. Agrigine's MCP server makes the same data and the same account features available to an assistant that the app shows to a person, without a second backend: it is one Cloudflare Worker, `agrigine/worker/src/`, deployed with `npm run deploy:mcp`.

### How a request flows

```
assistant ──POST /mcp (JSON-RPC)──▶ Worker (index.ts)
                                      │  tools/list, tools/call → tools.ts
                                      ├─ public data: fetch /data/api/… from the Pages site (edge-cached, parsed once per instance)
                                      └─ account data: POST /rest/v1/rpc/mcp_* to Supabase with the key's SHA-256
                                              └─ SECURITY DEFINER function: hash → owner → that owner's rows only
```

- **Transport:** MCP's Streamable HTTP in its stateless form. Every request is a complete JSON-RPC message; there are no sessions, no server-to-client stream, nothing stored in the Worker.
- **Public data** comes from the `api/` files that `pipeline/build_app.py` writes next to the app's data: `api/index.json` (every county, cities, file layouts), `api/county/<fips>.json` (one county's whole record), `api/season/<ST>-<crop>.json` (a state's counties for one crop, for ranking), plus the per-county daily file and the normals the app itself uses. They are small because the free tier allows 10 ms of CPU per request: parsing the app's 5 MB season binaries would blow that budget, a 30 KB county file does not.
- **Account data** never passes through the Worker's own storage. The assistant sends a personal key as `Authorization: Bearer agk_…`; the Worker hashes it (SHA-256) and calls Supabase functions with the hash. `mcp_owner(hash)` resolves it to an account for reads, `mcp_writer(hash)` for writes and refuses keys not marked `can_write`. Each function then reads or writes only that owner's rows. The Worker holds the project's publishable key, which is public by design, and nothing else.

### The tools

| Tool | Needs | What it does |
|---|---|---|
| `find_places` | nothing | County and city names → FIPS codes |
| `get_county_season` | nothing | One county, crop and season: yield vs trend, acres, season weather, drought, insurance by cause, storms, soil, irrigation, greenness |
| `get_county_history` | nothing | A county's 2000–2025 series for a crop |
| `get_daily_weather` | nothing | Day-by-day weather, soil moisture, water balance and the drought map for a date range |
| `rank_counties` | nothing | A state's counties ranked by any season measure |
| `my_farms` | personal key | The person's farms and saved farm models with their test scores and predictions |
| `my_records` | personal key | Their uploaded field records, optionally by county and crop |
| `my_reports` | personal key | Their saved reports: title, scope, blocks |
| `my_templates` | personal key | Templates they own, were shared, or that are public, with blocks |
| `get_report` | personal key | One saved report in full: scope and every block with its id and options |
| `create_report` | key allowed to write | A report in their account from places, crop, years and typed blocks (or a template); returns the link to open it |
| `save_report` | key allowed to write | Changes to an existing report: title, places, crop, years, focus season; blocks added, removed by id, or replaced |
| `save_template` | key allowed to write | A block layout saved as a template, private or public |
| `share_item` | key allowed to write | Share a report, template or saved view with another account by email, with an end date (reports always end) |

Tool descriptions carry the block types and their options, so an assistant can build a report that the report builder opens as-is: the spec it writes is the same settings format the builder saves and loads.

### Personal keys

Made on the Profile page under *AI assistants*. A key is 32 random bytes, shown once; only its SHA-256 goes into `mcp_keys` with a label, the `can_write` flag and a last-used time. The person chooses read-only (default) or "can create reports and templates, and share them", sees every key's permission and last use, and can revoke any key. No key can delete anything, change farm records, or read another account; a revoked key fails at the next call.

### Connecting

```bash
claude mcp add --transport http agrigine https://agrigine-mcp.agrigine-mcp.workers.dev/mcp                      # public data only
claude mcp add --transport http agrigine https://agrigine-mcp.agrigine-mcp.workers.dev/mcp \
  --header "Authorization: Bearer agk_…"                                                                        # with a personal key
```

Any other MCP client takes the same URL and header. The Profile page writes the exact command with the new key in it.

### Adding a tool

A tool is one entry in `TOOLS` in `worker/src/tools.ts`: a description, a JSON schema for its arguments, `run(env, args, ctx)`, and `account: true` or `writes: true` when it touches an account. Public-data tools read through `data.ts` (`loadIndex`, `loadCounty`, `loadSeason`, `loadCountyDaily`); account tools call `account(env, ctx, 'mcp_<function>', args)` with a matching `SECURITY DEFINER` function in Supabase. `tools/list` is built from the registry, so the client sees the new tool on its next connection.

## Predictive modeling

### The techniques, and where each is used

Agrigine uses machine learning where it measurably beats a simple baseline, and plain statistics everywhere else. Every candidate is tested the same way: predict each of 2016–2025 using only earlier seasons (a rolling-origin backtest), and keep a model only if it cuts the baseline's error on those unseen years by 5%. The models live in `models/`, one folder per family and per model, with a shared harness in `models/common/` (data loaders, feature blocks, the backtest, the metrics, the registry of model cards). The plan is `models/PLAN.md`.

| Technique | Is it ML? | Where it is used | Why here |
|---|---|---|---|
| **Gradient-boosted decision trees** (LightGBM) | Yes | The yield range (quantile objective, α = 0.1/0.9, with conformal calibration); the harvest ratio (L2 on the logit); challengers for planted acres (L1), rain quantiles and freeze dates (quantile) | Handles mixed inputs and nonlinear thresholds with little tuning; native quantile, Poisson and L1 losses. Boosted quantiles start too narrow, so every quantile model is widened by a conformal step on the latest known year. |
| **Linear trend, shrunk toward a group** | Statistics | Yield 1–3 seasons ahead (plain OLS on the county's last 15 seasons); season temperature and GDD (OLS on year, slope shrunk toward the climate region's median, w = n/(n+k)); hot nights and heat days (a Poisson log-linear trend, same shrinkage) | 26 seasons are too few for anything complex to beat a line reliably; the shrinkage lets thin counties borrow their region's slope. For yield, a robust (Huber) line with state shrinkage was tested and never won. |
| **Ridge regression on changes** | Statistics | Planted acres (the change in log acres from the last two changes, crop mix, the state's change, yield anomaly, drought, irrigation) | Acreage rotates: changes are negatively autocorrelated, which a regression on the last changes captures; worth 6–8% one season out and nothing beyond. |
| **Empirical quantiles** | Statistics | Season rain (p10/p50/p90 of the county's record, pooled with 4 neighbors when thin); freeze dates (q10/q50/q90), the safe planting date (spring q90) | Rain has no year-to-year memory and freeze-date drift is swamped by year-to-year spread, so the record's own distribution is the honest forecast; both were tested against learned challengers, which lost. |
| **Climatology** (the county's typical season) | Statistics | Everything no model claims yet for 2026–2028: drought summary, derived weather, storms, insurance payouts, monthly weather, the day-by-day layers past 2025 (the normal for the date) | Weather years ahead is unknowable; the honest prediction is the typical value, labeled as such. |
| **Least squares fitted in the browser** | Statistics | Farm models on Predict: *follow the county* (a ratio), *your own trend* (a line), *weather-adjusted* (trend plus drought weeks and rain, with light ridge shrinkage) | A farm has 5–20 seasons of data, so only tiny models are defensible. They are scored by leave-one-season-out against "just use your average", and run in milliseconds in the browser. |

No model is served at run time. Every score, with each earlier run of the model for comparison, is in `BENCHMARKS.md`, generated from the model cards; the full parameter tables are in each model's README and in the root README's *Predictive modeling → Training details*. The specifications, in short:

### Model specifications

```
HARNESS                                     models/common/backtest.py, metrics.py, registry.py
  folds       test year Y ∈ 2016..2025, horizon h: train = rows with answer year ≤ Y−h, test = answer year Y;
              skip a fold under 50 train or 5 test rows; scores pooled over the ten years, also by climate region
  skill       1 − err(model)/err(baseline); serves only if ≥ 0.05 (MIN_GAIN); a challenger replaces a candidate by the same 5%
  cards       run.py → outputs/<model>/{forecast,backtest}.parquet, scores.json, card.json; history/<model>/<timestamp>.json
  registry    outputs/registry.json: every card + the serving table keyed <working id>:<target>@<horizon>

ALPHA BETA  Y1  yield 1–3 seasons           models/alpha_yield/alpha_beta_yield_trend
  model       OLS line on year through the county's last 15 reported seasons (≥ 6), extended h; < 6 seasons: state slope through the mean
  tested      Huber line, slope = w·county + (1−w)·state, w = n/(n+k), k ∈ {6,12,24,48}: never +5% over OLS
  baseline    county expanding mean; metric MAE in crop units, thin counties (< 10 seasons) reported separately

ALPHA GAMMA Y2  yield range                 models/alpha_yield/alpha_gamma_yield_range
  target      q10, q90 of (yield / OLS trend at origin − 1) × 100 at T+h
  model       LightGBM objective=quantile α ∈ {0.1, 0.9}: num_leaves 15, min_data_in_leaf 100, lr 0.05, 400 trees, λ2 1,
              subsample 0.8, colsample 0.9; features volatility, seasons count, irrigated share, droughty %, AWS, NCCPI, lat, lon, h, region
  conformal   band widened by the 80% quantile of max(lo − y, y − hi) on the latest answer year in training
  baseline    the county's own q10/q90 of past anomalies (≥ 5 seasons, else the crop's pooled quantiles); metric mean pinball, coverage (target 0.80)

BETA BETA   L1  planted acres               models/beta_land/beta_beta_planted_acres
  target      log(acres[T+h] / acres[T]); model Ridge(alpha=1) on dlog1, dlog2, crop_mix, state_dlog1, anom_t0, harvest_ratio,
              irrigated_share, dsci_t0, log_acres, region, h (median-filled); challenger LightGBM L1 (15 leaves, 100/leaf, 300 trees)
  baseline    last value; metric MAE in log acres (also MAPE and acres)

BETA GAMMA  L2  harvest ratio, production   models/beta_land/beta_gamma_harvest_production
  target      logit(harvested / planted), clipped [0.01, 0.99]; model LightGBM L2 (15 leaves, 100/leaf, lr 0.05, 300 trees)
              on mean_dsci, weeks_in_d2_plus, extreme_heat_days, heavy_rain_days, precip_anomaly_pct, irrigated_share, ratio_mean, droughty_pct, region
  baseline    the county's mean ratio through the previous season; production = yield × planted × ratio (never fitted)

GAMMA BETA  C1  season temperature          models/gamma_climate/gamma_beta_season_temperature
  targets     tavg_c, gdd (OLS trend), extreme_heat_days, hot_nights (Poisson log-linear trend, 25 Newton steps) per crop window
  shrinkage   slope → climate region median, w = n/(n+k), k ∈ {0,6,12,24,48} chosen on h=1 (k=48 nearly everywhere)
  baseline    flat mean through the origin; metric MAE and bias

GAMMA GAMMA C2  rain distribution           models/gamma_climate/gamma_gamma_rain_distribution
  served      empirical p10/p50/p90 through the origin; < 20 seasons: pooled with the 4 nearest counties
  challenger  LightGBM quantile (15 leaves, 200/leaf, 300 trees) on lat, lon, region, trailing mean/sd, last 1 and 3 seasons, year; conformal
  baseline    the county's own quantiles; metric mean pinball over the three quantiles, coverage

EPSILON ALPHA F1  freeze dates              models/epsilon_frost/epsilon_alpha_freeze_dates
  targets     q10/q50/q90 of last spring and first fall freeze DOY at T+h; safe planting = spring q90; frost-free = fall q10 − spring q90
  shift       county quantiles + (trend at T+h − history mean), slope shrunk toward the region, k ∈ {6,12,24,48,∞}
  challenger  LightGBM quantile with target_year, lat, lon, region, history q10/q50/q90, mean, count, neighbors' mean; conformal
  baseline    the county's flat quantiles (< 8 seasons: pooled with 4 neighbors); metric pinball, coverage, safe-date miss share

FARM MODELS (browser)                        agrigine/lib/farmmodel.ts
  county_ratio (≥3 seasons) | own_trend OLS on year (≥5) | weather OLS on [year, rain_anom/10, d2_weeks], ridge 1.0 (≥8)
  split       leave-one-season-out; baseline = mean of other seasons; interval ±1.28 × RMSE(LOO residuals)
```

**How a prediction becomes a file.** Each model's `run.py` writes its forecasts and card. `models/common/registry.py` builds the serving table. `pipeline/build_app.py --with-predictions` calls `models/common/outputs.py`, which writes the served 2026–2028 values into the app's own formats: three more years in the season files (status letter `p`, with the yield and rain ranges as extra fields), the county-wide file (freeze medians, safe planting date, frost-free days, typical monthly weather), the `api/` files the MCP server reads, and `predict/index.json` with the cards. The app reads them like any other year; nothing in the app is model-specific.

### Features that use predictive modeling

- **The date dial past 2025.** Every season layer on the globe, the key, the hover card and the profile shows the predicted 2026–2028 value, labeled *Predicted*, with the timeline tinted from the first predicted day. Day-by-day layers past 2025 show the normal for the date until the Delta models land.
- **Ranges, not just points.** Predicted yields carry their 8-in-10 range (Alpha Gamma) and season rain is a p10–p90 range (Gamma Gamma); the profile and the reports show both.
- **The county profile's "Predictions for this season"**: the expected yield with its range and how the trend tested for that crop and horizon, the safe planting date and frost-free days.
- **Farm models on Predict**, built from the farmer's records, tested season by season, saved to the account, and toggled on in Explore and in reports; their 2026–2028 predictions start from the served county yield.
- **Reports through 2028.** Every chart hatches the predicted seasons; titles and the CSV mark predicted values.
- **The Predict page** lists every model card: what it predicts, how, against what, and what it serves, so the limits (sorghum on the county mean, freeze dates on the flat quantiles) are stated next to the numbers.
- **The MCP server** returns predicted seasons (`yield_status: predicted`) for 2026–2028 in `get_county_season`, `get_county_history` and `rank_counties`.

---

## Hosting

The site is a static export on **Cloudflare Pages** (direct upload with `wrangler`), the MCP server is a **Cloudflare Worker**, accounts are on **Supabase's** hosted free tier, and map tiles come straight from **NASA GIBS**. The whole stack runs on free tiers.

### Advantages

- **Zero cost at any realistic scale.** Static files on Cloudflare have no request or bandwidth charges; Workers allow 100,000 requests a day; Supabase's free tier covers a hackathon's worth of accounts.
- **Fast everywhere.** Files are cached at Cloudflare's edge; the first load is ~10 MB, and each later fetch (a crop, a daily channel, a county) is a few MB at most and cached after that. No server round-trip per interaction.
- **Nothing to keep alive.** No app server to crash, patch, scale or wake up. A deploy is a file upload, and a rollback is re-uploading the previous build.
- **Simple to reason about.** The browser's only writes go to Supabase, which enforces permissions in SQL. There is no middle tier where an authorization bug could hide.
- **Reproducible.** Because data and predictions are files in the repo, anyone can rebuild the exact site from a clone.

### Disadvantages

- **No server-side logic.** Anything that must stay secret (a paid API key, a private model) cannot ship, since all code runs in the browser or a tiny Worker. Personalized predictions on a farmer's private data must either be small enough to fit in the browser (the current approach) or wait for a hosted model.
- **Data updates are redeploys.** New seasons mean re-running the pipeline and notebooks and uploading again; there is no live feed. Fine for data that updates weekly or seasonally, wrong for anything real-time.
- **1.6 GB of built data lives outside git.** The repo holds the code that builds it; the files themselves go to Cloudflare Pages on deploy and to a GitHub release for cloners. A fresh rebuild from the sources takes about two hours of downloads (MODIS longer).
- **Free-tier limits and behavior.** Supabase pauses idle free projects after a week and must be restored by hand; Workers are capped at 10 ms of CPU per request, which is why the MCP server only serves pre-cut small files; Pages limits one file to 25 MiB.
- **Direct-upload deploys are manual.** Pushing to Git does not deploy; someone has to run the deploy command, and there is no preview environment per branch unless one is set up.
- **Public data URLs.** Every data file is a public URL by design. That is right for public data, but per-user data must never be put in `public/`, which is why farm records live only in Supabase.
