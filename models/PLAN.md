# The Pantheon: implementation plan

How Agrigine goes from three hackathon notebooks on four states to the full Pantheon: eight model families, their eighteen specialists, eight experimental Alpha models, and Pantheon itself, the fine-tuned language model that runs them. Everything lives under `models/`. This file is the plan; each family folder holds its own README with the running state of its models.

The source of this plan is the Pantheon spec page. Where that page gives a measured property of the data ("lag-1 of detrended yield 0.010"), it was measured on the four-state data; the first job of every family is to re-measure it on all 3,109 counties and keep or change the design accordingly.

---

## 1. Principles the whole thing runs on

These are not aspirations; they are checks a model has to pass to be served.

1. **Rolling-origin backtest.** Every test year 2016–2025 is predicted from data that had finished before it. Scores pool over the ten years. For day-by-day models, training rows stop where a label window would reach the test year.
2. **A baseline is mandatory and named.** The number the user would otherwise rely on: the county expanding mean, the trend, last year's value, the calendar normal, the usual rate for the month. Every model card states which.
3. **Keep only if it wins by 5%.** `skill = 1 − error(model) / error(baseline)`. Under 0.05 the app serves the baseline and labels it *typical for this county*. A negative result is still published.
4. **One crop at a time.** Six crops, three units (bu/ac, lb/ac for cotton and rice, production in bu, bales, cwt). Crop models never pool raw yields; they may pool anomalies (percent of trend) across crops only where a card says so.
5. **Every prediction has a range.** An 80% interval, from quantile models or from backtest residuals, and the backtest reports the realized coverage (target 0.80 ± 0.05).
6. **Gaps stay gaps.** Gradient boosting reads NaN natively. Targets are never imputed. Features are imputed only inside a pipeline that records it (the neural-network candidates).
7. **An Alpha replaces a specialist only on the specialist's own test.** Head by head, target by target. Until then the specialist serves the app and the Alpha's score is published beside it.
8. **Reproducible.** `random_state=0`, pinned versions, one command per model, outputs with a manifest. A re-run on the same data gives the same files.

---

## 2. Repository layout

```
models/
├── PLAN.md                         # this file
├── README.md                       # how to run things; links to every family
├── environment.yml / requirements.txt   # pinned: python 3.11, numpy 2.2, pandas 2.2, pyarrow, scikit-learn 1.6.1,
│                                   #   lightgbm 4.x, torch 2.x (Alpha models), statsmodels, lifelines, joblib, matplotlib
├── common/                         # shared code every model imports (a package: `from models.common import ...`)
│   ├── data.py                     # loaders for data/national/*.parquet with the county order the app uses
│   ├── blocks.py                   # the six feature blocks S L C W D U, built once, cached as parquet
│   ├── backtest.py                 # rolling-origin folds, pooled scoring, skill, coverage, the 5% rule
│   ├── metrics.py                  # MAE, pinball, Brier, AUC, Poisson deviance, decile lift, reliability
│   ├── registry.py                 # the model card format, outputs manifest, promotion (Alpha vs specialist)
│   ├── outputs.py                  # writers for the app's file formats (season bins, daily channels, future.json)
│   └── parallel.py                 # joblib helpers: memmapped arrays, one BLAS thread per worker
├── alpha_yield/                    # family folders, one per Greek letter
│   ├── README.md                   # the family: what it covers, status of each model, re-measured statistics
│   ├── alpha_alpha_all_yield/      # the experimental Alpha (built last)
│   ├── alpha_beta_yield_trend/     # Y1
│   ├── alpha_gamma_yield_range/    # Y2
│   ├── alpha_delta_yield_nowcast/  # Y3
│   └── alpha_epsilon_loss_warning/ # Y4
├── beta_land/                      # L1 L2 L3 + Beta Alpha
├── gamma_climate/                  # C1 C2 + Gamma Alpha
├── delta_drought/                  # D1 D2 D3 D4 + Delta Alpha
├── epsilon_frost/                  # F1 (Epsilon Alpha; its challenger is the survival model)
├── zeta_risk/                      # R1 R2 + Zeta Alpha
├── eta_satellite/                  # S1 (Eta Alpha; challenger is the linked canopy→yield model)
├── theta_farm/                     # P1 (Theta Alpha; browser code lives in agrigine/lib, this folder holds the tests)
├── pantheon/                       # the agent: data generation, fine-tuning, evaluation, serving
└── outputs/                        # every model's predictions, scores and manifest (gitignored; published as a release)
    └── <code>/                     # e.g. outputs/alpha_beta/: backtest.parquet, forecast.parquet, scores.json, card.json
```

Each model folder has the same four things:

```
alpha_beta_yield_trend/
├── README.md        # the model card: target, grain, horizon, features, method, baseline, test, why, status, scores
├── notebook.ipynb   # the exploratory, documented version: measurements, plots, the backtest, the final fit
├── run.py           # the same thing as a script: `python -m models.alpha_yield.alpha_beta_yield_trend.run`
└── model.py         # the model class: fit(train) / predict(test) / predict_interval, imported by run.py and by the Alpha
```

The notebook is where the reasoning is written down and read; `run.py` is what CI and the release build call. They share `model.py`, so they cannot drift.

Naming: folders are `<family letter>_<family slug>/<family letter>_<model letter>_<slug>/`. The working ids from the spec (Y1, D4, ...) appear in each README's first line so both names find the same thing.

---

## 3. Shared infrastructure (build first, everything depends on it)

### 3.1 `common/data.py`

One function per table, returning pandas with `fips` as text and the county order fixed to `data/national/counties/counties.parquet` (the app's order, so outputs line up with its files). Daily tables load into `[day][county]` float32 arrays once and cache to `.npy` under `outputs/cache/` (13 channels × 9,497 days × 3,109 counties × 4 bytes ≈ 1.5 GB; fits in 16 GB with memmap).

### 3.2 `common/blocks.py`: the six feature blocks

Built once per data refresh and cached as parquet keyed by `(fips, crop, year)` or `(fips, day)`. Every model takes its inputs from these; no model computes a feature on its own.

| Block | Grain | Columns | Notes |
|---|---|---|---|
| **S place** | county | `aws`, `droughty`, `nccpi_<crop>`, `lat`, `lon`, `land_km2`, `state`, `climate_region` | `climate_region` = NOAA climate region of the state, so models have a categorical coarser than 49 states |
| **L history** | county × crop × year T | target at T, T−1, T−2; expanding mean and count through T; **trailing trend** level and slope at T (OLS over the last 15 reported seasons, ≥ 6 points, else NaN); county volatility (SD of detrended residual through T); state trend slope through T | Computed strictly from seasons ≤ T, so no leakage into year T+h |
| **C normal** | county × calendar slot | normal (2000–2025 mean, ±7-day smoothing) for every daily channel; the departure from it on any day | The spec allows the full-period normal as a known, minor leak; the backtest harness also offers `normals_through(year)` for a strict run on the key models |
| **W season so far** | county × crop × day of season | season-to-date rain, GDD, days ≥ 35 °C, nights ≥ 22 °C, flowering-month heat; 30-day rain, high, water balance, VPD departures; soil moisture and departure; fraction of season | The daily cube `[feature][season][day][county]`; built per crop, memmapped, sampled every 7th day for training |
| **D drought state** | county × day | DSCI now, D2+ share now, 28-day DSCI change, 90-day water balance; season-to-date mean DSCI and weeks in D2+ | From the weekly maps expanded to days |
| **U land use** | county × crop × year | planted, harvested, harvest ratio, irrigated share, irrigated and dryland yields, crop mix (each crop's share of the county's planted acres) | From `nass_county.parquet` with the practice column |

### 3.3 `common/backtest.py`

```python
folds(kind='season'|'daily', test_years=range(2016, 2026), horizon=...)
  → for each test year: (train rows, test rows), with the window rule applied
score(preds, truth, kind) → MAE / pinball / Brier / AUC / coverage, pooled
skill(model_err, baseline_err)
decide(skill) → 'model' if skill >= 0.05 else 'baseline'
```

Every `run.py` calls `backtest(model, baseline, folds)` and gets back a `scores.json` in one shape, so BENCHMARKS.md is generated from the registry rather than written by hand.

### 3.4 `common/registry.py` and the model card

`card.json` per model: code, working id, family, kind (simple / stat / ml / nn / llm), algorithm, target, grain, horizon, features (with the block each comes from), method, baseline, test, scores (per target, per horizon, with n), coverage, decision (model or baseline), outputs (file paths), trained-on data version, software versions, run time, hardware. `registry.build()` collects every card into `outputs/registry.json`, which the app and the MCP server read to say which model serves which layer and how it tested.

**Promotion rule, in code:** for every target an Alpha claims, the registry compares its score with the specialist's on the specialist's test. The serving table lists the winner per target. The app reads the serving table; nothing is hard-coded.

### 3.5 `common/outputs.py`

Writers for exactly the formats `agrigine/lib/predict.ts` and `lib/data.ts` read: `predict/<year>.bin` (int16 `[channel][county][day]`), `predict/static.bin`, `predict/future.json` (season fields for 2026–2028 appended to the bundle), and new per-crop future season files to match the national split layout (`season/<crop>.future.bin`). One function per output type; models never write app files themselves.

### 3.6 Compute budget (Apple M2, 8 cores, 16 GB)

| Work | Rows | Estimate |
|---|---|---|
| Season-level backtests (Y1, Y2, L*, C*, F1, R*, D4) | up to 3,109 × 6 crops × 26 ≈ 485k rows per table | seconds to minutes each |
| Daily classifier D1 | 9,497 days × 3,109 = 29.5M rows; every 7th day → 4.2M per fold | ~2 min per fold, 20 folds, LightGBM |
| In-season yield Y3/Y4 | cube per crop ≈ 23 × 26 × 304 × 3,109 float32 = 2.3 GB for wheat | one crop at a time, float16 storage, every 7th day → fits |
| Alpha neural networks | same rows as the specialists | PyTorch on the M2 GPU (MPS); hours, not days |
| Pantheon fine-tune | 10–30k trajectories, 7B base, LoRA | not on the laptop: one rented GPU for a few hours, or a 3B base on the M2 overnight |

LightGBM replaces scikit-learn's HistGradientBoosting where speed matters (national D1, Y3): same algorithm, 3–5× faster, native quantile, Poisson, Gamma and Tweedie losses, monotone constraints and categorical features. scikit-learn stays for the statistical models and as the fallback.

---

## 4. The families, model by model

For each model: what is built, in what order, and what "done" means. Hyperparameters are starting points; the backtest decides.

### Alpha · Crop yield

Re-measure first: lag-1 autocorrelation of the detrended anomaly, trend R² by crop, counties with < 10 seasons, all on national data.

**Alpha Beta · Yield trend, 1–3 seasons (Y1)** — priority 1
- Target: `yield[county, crop, T+h]`, h = 1, 2, 3, six crops.
- Method: Huber regression on year over the county's last 15 reported seasons (≥ 6). Slope shrunk toward the state slope: `slope = w·county + (1−w)·state`, `w = n / (n + k)`, k chosen by backtest (grid 3…12). Level from the county. Counties with < 6 seasons: state trend through the county's mean.
- Features used: L (trend level, slope, count, volatility), S (nccpi, aws), U (irrigated share) for the shrinkage weight only.
- Baseline: county expanding mean; secondary: the plain OLS trend the app ships.
- Test: MAE in crop units, pooled 2016–2025; separately for counties with < 10 seasons.
- Outputs: `forecast.parquet` (fips, crop, year, h, yhat), feeds Y2, Y3, L2, R1, P1 and the app's 2026–2028 yields.
- Done when: skill vs expanding mean ≥ 0.05 for corn and soybeans nationally (expected ~+40%), and the thin-county MAE beats the plain trend.

**Alpha Gamma · Yield range (Y2)** — priority 1
- Target: q10 and q90 of `anomaly_pct[T+h]` where anomaly is relative to Alpha Beta's trend.
- Method: LightGBM `objective=quantile`, α ∈ {0.1, 0.9}, one model per crop, counties pooled; `num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=400, lambda_l2=1`.
- Features: county volatility, irrigated share, droughty, aws, nccpi, state, climate region, h.
- Baseline: the county's own empirical q10/q90 of past anomalies.
- Test: pinball loss at both quantiles; coverage of 2016–2025 outcomes (target 0.80).
- Done when: pinball skill ≥ 0.05 and coverage within 0.75–0.85.

**Alpha Delta · In-season yield nowcast (Y3)** — priority 2
- Target: `(final yield / trailing trend − 1) × 100` on day d.
- Method: LightGBM `objective=l1`, monotone constraints (−1 on heat days, hot nights, 30-day high departure, VPD, DSCI now, DSCI mean, D2+ weeks), `num_leaves=15, min_data_in_leaf=200, lambda_l2=2, n_estimators=300, learning_rate=0.05`. Centered on the training mean anomaly. Every 7th day of each training season. One model per crop; corn and soybeans first.
- New inputs vs the hackathon: irrigated share (U), flowering-month heat (W), NDVI anomaly when Eta lands.
- Baseline: trend alone (0%).
- Test: MAE by day of season; the skill curve; the August 1 inspection list.
- Done when: soybean end-of-season skill ≥ 0.10 nationally and at least one more crop clears 0.05. Corn is the open question; irrigation is the hypothesis.

**Alpha Epsilon · Crop-loss warning (Y4)** — priority 2
- Target: `1[final yield ≤ 0.9 × trend]` on day d.
- Method: LightGBM binary with `scale_pos_weight` for the ~12% positive rate, isotonic calibration fitted on the fold's held-out year (nested: calibrate on the year before the test year).
- Baseline: the D2+ list on the same day.
- Test: Brier, AUC, reliability curve; August 1 catch rate at matched list length.
- Done when: catch rate beats the drought list on corn and soybeans nationally and the reliability curve is within ±0.05.

**Alpha Alpha · All of crop yield (experimental)** — after the four specialists
- A PyTorch multi-task model: county embedding (from S, L, U), a 1-D CNN/GRU over the season-to-date daily sequence (W, D channels), heads for trend level, q10/q90, in-season anomaly, loss probability. Loss = sum of head losses (Huber, pinball, L1, BCE) with uncertainty weighting. Trained with the same folds; early stopping on the fold's prior year.
- Promotion: head by head against Alpha Beta…Epsilon.

### Beta · Land use

Re-measure: lag-1 of planted acres (expected ≈ 0.67), harvest ratio distribution by crop, irrigated-share coverage.

**Beta Beta · Planted acres (L1)** — priority 1: Ridge on `log(acres[T+1]/acres[T])` with features acres T, T−1, T−2 (logs), crop mix, state acres change, yield anomaly at T, harvest ratio at T, irrigated share, DSCI at origin. Then a LightGBM challenger. Baseline: last value. Test: MAE on log acres, reported in acres. Output: planted acres 2026–2028.

**Beta Gamma · Harvest ratio and production (L2)** — priority 1: LightGBM on `logit(harvested/planted)` with D and W season fields, heavy rain days, irrigated share, county mean ratio, crop. Production = Alpha Beta yield × Beta Beta planted × predicted ratio, range propagated by sampling the three intervals. Baseline: county mean ratio. Output: harvested acres and production per season.

**Beta Delta · Irrigated share (L3)** — priority 3: last value + state drift; LightGBM only if it wins. Feeds Y2/Y3.

**Beta Alpha · All of land use (experimental)**: chained LightGBM with the constraint harvested ≤ planted and crop shares summing to the county's cropland; evaluated per target against the three specialists.

### Gamma · Season weather

Re-measure: GDD and hot-nights trend R² and slope, rainfall lag-1 and trend R², per climate region.

**Gamma Beta · Season temperature (C1)** — priority 1: per county, climatology + linear warming trend with the slope shrunk toward the climate region's (hierarchical ridge; implement as a mixed model with `statsmodels` or as empirical-Bayes shrinkage like Alpha Beta). Poisson GLM for day counts (heat days, hot nights). Targets: tavg, gdd, hot nights, heat days, monthly highs. Baseline: the flat 26-year mean. Test: MAE and **bias** (the flat mean is biased cold; report the bias in °C and GDD).

**Gamma Gamma · Season rainfall distribution (C2)** — priority 1: empirical p10/p50/p90 per county from its own record, smoothed with the k nearest counties (k = 4, inverse-distance) when a county has < 20 seasons of a window. This is the baseline by definition; a LightGBM challenger is backtested and its (expected ≈ 0) skill published. Output: rain as a range labeled typical; replaces the hard-coded 0% anomaly.

**Gamma Alpha · All of season weather (experimental)**: per-field margins from Gamma Beta/Gamma plus a Gaussian copula fitted on each county's standardized residuals; sample 1,000 joint seasons per county for 2026–2028; output scenario quantiles and feed Zeta.

### Delta · Drought and water

Re-measure: share of county-weeks in D2+, fade curves per channel (already done in the pipeline notebook: soil half-life 107 days), DSCI weekly autocorrelation.

**Delta Beta · Severe drought in 4 and 8 weeks (D1)** — priority 1: the proven model at national scale. LightGBM binary, `num_leaves=31, min_data_in_leaf=200, learning_rate=0.08, n_estimators=250, lambda_l2=1`, features D + C departures + S + day-of-year sin/cos + climate region. Training rows every 7th day, label windows closed before the test year. Calibration by isotonic regression on the prior year. Baselines: county × month usual rate (training years only), same-as-now. Tests: Brier skill, AUC, reliability, on all days and on onsets. Output: `drought_4w`, `drought_8w` daily channels for 2000–2025 (leave-one-year-out) and 2026–2028 (fade toward usual rate from the last prediction).

**Delta Gamma · Drought intensity path (D2)** — priority 2: LightGBM regressors on `DSCI[w+k] − DSCI[w]` for horizon buckets 1–4, 5–12, 13–26 weeks; features DSCI now and lags 4/8/12 weeks, D-level shares, 30/90-day water balance departures, soil moisture departure, week of year, county normal DSCI. Beyond 26 weeks: fade to normal at the measured rate. Baselines: persistence (short), county normal (long). Output: the weekly drought map for 2026–2028 (replaces the pure fade).

**Delta Delta · Soil moisture and water balance (D3)** — priority 2: AR(2) on departures from the calendar-day normal, fitted per county (statsmodels `AutoReg` or closed-form Yule–Walker), versus the measured fade curve. Only storage channels (soil, wb30, rain30, dry); single-day channels stay at normal. Test: MAE by lag bucket.

**Delta Epsilon · Season drought summary (D4)** — priority 3: LightGBM Poisson for weeks in D2+, ordinal (cumulative-logit via stacked binaries) for worst severity, features from the origin state. One season out only.

**Delta Alpha · All of drought and water (experimental)**: temporal convolutional network over 180 days × ~20 channels per county, heads for D1 (2), D2 (26 weeks), D3 (lag buckets), D4. The family with the most rows, so the one where a neural net has a real chance; train on MPS, batch by county-day windows.

### Epsilon · Frost and planting

**Epsilon Alpha · Freeze dates and safe planting (F1)** — priority 1, the family's only model. Quantile LightGBM (α = 0.1, 0.5, 0.9) on last spring and first fall freeze DOY with features year, latitude, longitude, elevation proxy (from lat/lon and the county's mean Tmin as a stand-in until an elevation table is pulled), county history quantiles. Counties with unreliable freeze records borrow from neighbors. Baseline: the county's flat quantiles. Test: safe dates from 2000–2018, late-frost share on 2019–2025 (≤ 10%); pinball on dates. The **challenger** is the survival model: a discrete-time hazard over day of year (lifelines `CoxTimeVaryingFitter` or a logistic hazard per day with spatial smoothing), from which the risk curve and all quantiles come consistently. Output: frost risk by date (`frost_spring`, `frost_fall` static channels), safe planting date, frost-free days, now drifting with year.

### Zeta · Risk and loss

Re-measure: share of zero-payout county-years by cause, concentration (top 1% share), storm count between-county variance.

**Zeta Beta · Insurance loss risk by cause (R1)** — priority 2: two-stage LightGBM per cause: binary for any payout; Gamma regression for `$ per planted acre` where > 0; expected loss = p × amount. Features: county payout history (10-year mean and share of years paid), policies indemnified lag, Gamma Beta temperature forecast, Delta drought forecast / season summary, Alpha Gamma downside range (q10), irrigated share, aws, crop. Baseline: 10-year mean payout per cause. Tests: AUC; decile lift (dollars in top 10% of predicted risk); per-acre MAE. Price decline modeled separately (it is a market effect).

**Zeta Gamma · Storm frequency (R2)** — priority 3: Poisson GLM with county rate shrunk toward the regional rate, season length as offset, a year term for reporting changes. Damage dollars stay a county average with the page saying so (top 1% of county-years hold ~90% of damage).

**Zeta Alpha · All of risk and loss (experimental)**: multi-task LightGBM with Tweedie loss over every cause and storm type, storm counts feeding matching causes, Gamma Alpha scenarios feeding weather causes.

### Eta · Satellite

Blocked on the MODIS pull (≈ 5 days for the country; resumable, running). Until then the family README records the plan and the pull's progress.

**Eta Alpha · Greenness (S1)** — priority 3, the family's only model: LightGBM on season (ndvi_max, ndvi_mean, evi_mean, peak DOY) and in-season (NDVI anomaly per 16-day composite) targets from W, D, soil moisture, GDD to date, last season's greenness, crop mix. Baseline: county mean per composite. Then re-run Alpha Delta/Epsilon with NDVI anomaly as an input and report the added skill. Challenger: the linked canopy → yield model.

### Theta · Your farm

**Theta Alpha · Farm yield (P1)** — priority 2, the family's only model, fitted in the browser. The county forecast is evidence, not the answer (decision of 2026-10-20): the farm's own record stays the primary signal. Rewire `agrigine/lib/farmmodel.ts` so that (1) the county forecast (Alpha Beta), its range (Alpha Gamma) and its drought outlook (Delta) enter the weather-adjusted farm model as inputs beside the farm's own trend and season inputs, so a farm that consistently beats or lags its county, or irrigates when the county does not, keeps that difference; (2) the farm's prediction is blended with the county forecast as a prior, `w = n/(n+k)` on the farm's own model where n is its seasons, with k chosen by the leave-one-season-out test across the sample farms rather than fixed; (3) the range is the farm's own leave-one-out residual, widened but never narrowed by the county's range, and a farm that shows its own trend keeps it; (4) the app shows "your farm" and "county forecast" as two labeled numbers side by side with the gap explained, never one substituted for the other. Tests live in `models/theta_farm/` as a Python mirror of the TypeScript (same formulas, same sample farms) so the browser code is checked against the backtest harness. Challenger: hierarchical Bayesian across crops by a small variational routine (ported to TypeScript only if it wins on the sample farms).

**Theta Beta · Farm yield with a trust slider (P2)** — decision of 2026-10-20: the same model as Theta Alpha, with the county-forecast weight exposed to the farmer as a slider ("trust my records more / trust the county more") whose default is Theta Alpha's tested k. Both ship; the slider's position is saved with the farm model, the app labels any moved slider as the farmer's setting, and the leave-one-season-out score shown is always the one at the tested default, so a slider cannot manufacture a better score. Tested like Theta Alpha; its card reports the score at the default and the spread of scores across the slider's range on the sample farms.

---

## 5. Build order and milestones

Each step ends with: cards and scores in the registry, outputs in the app's formats, BENCHMARKS.md regenerated, a deploy.

| Step | Models | Why this order | Deliverable |
|---|---|---|---|
| **0. Infrastructure** | `common/` | Everything imports it. The feature blocks and the harness are where most bugs would otherwise be duplicated. | Blocks cached; the hackathon's four-state scores reproduced through the new harness as a regression test (same numbers ± rounding). |
| **1. The annual engine** | Alpha Beta, Alpha Gamma, Beta Beta, Beta Gamma, Gamma Beta, Gamma Gamma, Epsilon Alpha | One season-level table and one fold loop serve all of them. Replaces every flat average the app shows for 2026–2028. | 2026–2028 season fields for every county and crop: yields on trend with ranges, acres, production, season temperature, rain as a range, freeze dates with drift. App shows 2026–2028 again. |
| **2. Drought chance** | Delta Beta | Proven design, national compute. | `drought_4w/8w` channels 2000–2028. |
| **3. In-season yield** | Alpha Delta, Alpha Epsilon | Need Alpha Beta's trailing trends and the W/D cube. | `yield_<crop>` daily channels; the loss-risk layer and watch list. |
| **4. Paths and money** | Delta Gamma, Delta Delta, Zeta Beta, Theta Alpha, Theta Beta | Drought map and soil moisture that move after 2025; insurance risk; the farm model taking the county forecast as evidence, not as the answer. | Weekly maps and daily storage channels for 2026–2028; payout risk layers; Predict page on the new county forecasts. |
| **5. Small gains, honest negatives** | Beta Delta, Delta Epsilon, Zeta Gamma | Cheap once the engines exist; mostly confirm the baseline. | Cards with published skill, baseline served where it wins. |
| **6. Satellite** | Eta Alpha | When MODIS lands; then re-run step 3 with NDVI. | Greenness layers; a better corn nowcast or a documented null. |
| **7. The Alphas** | Alpha Alpha, Beta Alpha, Gamma Alpha, Delta Alpha, Zeta Alpha, challengers for Epsilon, Eta, Theta | Each needs its specialists to be tested against. | Promotion table in the registry; the app switches target by target. |
| **8. Pantheon** | the agent | Needs steps 1–3 serving so trajectories use real tool results. | See §7. |

Step 0 and 1 are the next two weeks of work; 2 and 3 the two after. Steps 4–6 are days each. The Alphas and Pantheon are open-ended research with a defined stopping rule (they must beat the specialist / the base model).

---

## 5a. Corrections after the step-3 review (2026-10-20)

A review of the built models against this plan found four places where the build was thinner than the plan, plus two conventions. Each is fixed by remaking a model or adding one; none is a patch to the app alone.

| # | What was thinner than planned | Fix | Where | Step |
|---|---|---|---|---|
| 1 | Freeze dates came out as q10/q50/q90 and a safe date only; the plan's *risk curve by date* (`frost_spring`, `frost_fall` channels: the chance of another freeze after any spring date, of a freeze by any fall date) was not produced, and the survival challenger was not built | **New model, Epsilon Beta · Frost risk by date (F2).** A discrete-time hazard model: for each county and day of year, the chance that the last spring freeze is still to come (the first fall freeze has already come), fitted as a logistic hazard over day of year (a spline), the county's history, its neighbors' hazard (spatial pooling) and the year (drift). The quantiles and the safe planting date fall out of the same curve, so Epsilon Alpha's served dates become this model's where it wins; the curve goes out as the two static channels the app's *Frost risk for this date* layer reads. Baseline: the empirical share of years (the hackathon's curve). Test: Brier of the curve on every day of 2016–2025, the safe-date miss share (target ≤ 10%), pinball on the implied quantiles against Epsilon Alpha. | `epsilon_frost/epsilon_beta_frost_risk/` | 4a |
| 2 | Day-by-day layers past 2025 show the flat normal and the weekly drought map is empty past 2025; the hackathon build faded each channel from its Dec 31, 2025 departure | **Delta Delta (D3) and Delta Gamma (D2) pulled forward**, built in that order. Delta Delta's *baseline* is the measured fade itself (normal + departure × r[lag]) for every storage channel, so the app recovers the hackathon behaviour the day it lands; its AR(2) candidates then have to beat the fade. Delta Gamma gives the weekly DSCI path (and the map level from the DSCI) for 2026–2028. `outputs.py` gains `daily/<2026–2028>/<channel>.bin` and `drought/<2026–2028>.bin` writers. | `delta_drought/delta_delta_soil_moisture/`, `delta_drought/delta_gamma_drought_path/` | 4a |
| 3 | Gamma Beta models four season fields; the plan also listed the monthly highs, and the profile's 2026–2028 monthly rain and highs are plain means | **Gamma Beta remade with monthly targets**: the monthly mean daily high per calendar month on the same shrunk warming trend, and the monthly rain as a distribution by Gamma Gamma's method (p50 served, p10/p90 kept). Writes `tmax_m1..12` and `rain_m1..12` for 2026–2028. | `gamma_climate/gamma_beta_season_temperature/` (same card, more targets) | 4a |
| 4 | Production for 2026–2028 is a point value; the plan propagated a range through the three intervals | **Beta Gamma remade with a production range**: Monte Carlo over the yield band (Alpha Gamma), the acreage interval (Beta Beta's backtest residual quantiles per crop and horizon) and the ratio interval (Beta Gamma's residual quantiles), 2,000 draws per county; `production_q10`, `production_q90` written beside `production` and shown in the profile and the reports. | `beta_land/beta_gamma_harvest_production/` | 4a |
| 5 | Alpha Beta's shrinkage weight was `n/(n+k)` alone; the plan had soil (NCCPI, AWS, drought-prone share) and irrigation modulating the weight | **Tested** (`test_modulated_shrinkage.py`): `k_eff = k · exp(b · z)` with z the standardized drought-prone share or dryland share, k ∈ {6, 24}, b ∈ {−1, +1}, against plain OLS on horizon 1 for every crop. The result is in the card's notes and in BENCHMARKS.md. | `alpha_yield/alpha_beta_yield_trend/` | done |
| 7 | Deviations from the plan were only visible in a model's README | **Every card carries a `deviations` list** (what the plan said, what was done, why), rendered in BENCHMARKS.md under each model and collected in one "Deviations from the plan" section, and shown on the Predict page's cards. A run that departs from this plan must say so there. | `common/registry.py`, `common/outputs.py`, the Predict page | done |

Step **4a** runs before the rest of step 4 (Zeta Beta, Theta Alpha). Alpha Epsilon (the loss warning) is also remade in the same pass: it gains the drought map in effect, Delta Beta's 4- and 8-week drought chance and Alpha Delta's nowcast for the same day as inputs (all from the leave-one-year-out files, so nothing from the test year leaks), which is what a warning should already know; it serves only where its watch list holds more losses than the drought list.

---

## 6. How a model reaches the app

1. `run.py` writes `outputs/<code>/forecast.parquet` (and `backtest.parquet`, `scores.json`, `card.json`).
2. `registry.build()` merges cards, applies the promotion rule, writes `outputs/registry.json` with the serving table: for every app layer, which model's output to use.
3. `common/outputs.py` writes the app files from the serving table: `agrigine/public/data/predict/` (daily channels 2000–2028, static channels, index with scores) and per-crop future season files. The build step `pipeline/build_app.py` gains a `--with-predictions` flag that includes them.
4. `agrigine/lib/daily.ts`'s `LAST_YEAR` returns to 2028 when the index says predictions exist; `lib/predict.ts` reads the registry for the scores shown on Predict and in profiles.
5. The MCP server gets `consult_<code>` tools: each reads the model's pre-run outputs (never runs a model) and returns the prediction with its range, baseline, skill and card. Pantheon uses these.
6. `npm run deploy`.

Predictions stay pre-run files. Nothing in the Pantheon is served live except Pantheon itself.

---

## 7. Pantheon, the agent

The one model that is not fitted to farm data. Built after step 3 so every training trajectory has real tool results.

**Base model.** An open-weight instruct model with native tool calling, 3–8B parameters. Candidates: Qwen2.5-7B-Instruct, Llama-3.1-8B-Instruct, Qwen2.5-3B-Instruct as the cheap fallback. The choice is made by running the evaluation in 7.4 on each untuned candidate with the full tool set and a strong system prompt; the best untuned one is the base.

**Tools.** Every `consult_<code>` tool from §6 plus the data tools the MCP server already has (`find_places`, `get_county_season`, `get_county_history`, `get_daily_weather`, `rank_counties`, and the `my_*` tools when a key is present). Tool schemas come from the registry so a new model is a new tool with no hand editing.

**7.1 Training data (`pantheon/data/`)**
- *Question templates* over real counties, crops, dates and horizons ("Is it safe to plant {crop} in {county} after {date}?", "Which {state} counties are most likely to lose {crop} this year?", "How does {county}'s yield range compare with {county2}?"), each with a generator that knows which tool answers it and what the answer should contain. Plus hand-written farmer and researcher phrasings (target: 300 written, paraphrased by a teacher model into 3,000).
- *Trajectories*: a teacher model (a large hosted model) answers each question by calling the real MCP tools; tool results are recorded verbatim.
- *Filter*: keep a trajectory only if every number in the final answer appears in a tool result, every FIPS/crop/date argument is valid, and the model called owns the target per the registry. Target 10,000–30,000 kept trajectories; held-out counties (10% of counties, whole) never appear in training.
- *Limits set*: questions the data cannot answer (a storm on a date years out, a county outside the lower 48, a crop price, a field-level question) where the right answer says so and names what would answer it. ~1,000.
- *Explanations*: "how does the drought model work / how well did it test" questions answered from the model cards.

**7.2 Fine-tuning (`pantheon/train/`)**
- Supervised fine-tuning with LoRA (rank 16–64, all attention and MLP projections) on assistant turns only; tool results are context, never targets. 2–3 epochs; learning rate 1e-4; bf16.
- Preference tuning with DPO on constructed pairs: grounded answer vs one with an invented number; right tool vs plausible wrong tool; "typical for this county" vs an overclaimed forecast when the serving table says baseline.
- Hardware: a rented A100/H100 for a few hours for the 7B; the 3B base trains on the M2 (MPS) overnight.

**7.3 Serving (`pantheon/serve/`)**
- 4-bit quantized weights with the adapter merged, served by a small OpenAI-compatible server (vLLM on a GPU host, or llama.cpp on a CPU host for the 3B). The app's "Ask Pantheon" box and the MCP server call it. Cost is the one line item in the project that is not free; the fallback is the untuned base model behind the same tools.

**7.4 Evaluation (`pantheon/eval/`)**
- Held-out counties and held-out question templates.
- Tool choice accuracy; argument validity; faithfulness (share of numbers in the answer found in a tool result, target 100%); honesty (labels baseline answers as typical; declines the limits set); latency and cost per answer.
- Baseline: the untuned base model with the same tools and system prompt. The adapter ships only if it beats it on every metric.
- Guardrails in code, not only in weights: the answer post-processor rejects any number not present in a tool result in the same conversation.

**7.5 App integration**: an "Ask Pantheon" box on Explore, Report and Predict; every answer lists the models consulted (their codes link to their cards).

---

## 8. Documentation and benchmarks

- `BENCHMARKS.md` becomes generated: `python -m models.common.registry --benchmarks > BENCHMARKS.md`, one section per family, one table per model, the promotion table, and the hackathon four-state numbers kept at the end as the baseline run.
- Each family README has: the re-measured statistics that justify its designs (the spec's "why" numbers, on national data), the status of each model (planned / built / serving / replaced by Alpha), and what the app shows for it.
- `models/README.md`: how to set up the environment, run one model, run everything (`python -m models.run_all --step 1`), rebuild the app files, and regenerate the benchmarks.

---

## 9. Risks and how each is handled

| Risk | Handling |
|---|---|
| 3,109 counties × daily cubes exceed RAM | Per-crop cubes, float16 on disk, memmapped; every 7th day for training; LightGBM's histogram binning |
| Leakage through normals or trends | L block computed through T only; `normals_through(year)` option; the harness asserts no training row's answer year ≥ test year |
| National heterogeneity (irrigated West vs rainfed Midwest) | climate region and irrigated share in every model; scores reported by region as well as pooled |
| Cotton and rice have thin, regional coverage | shrinkage toward state; thin-county MAE reported separately; baseline served where the model does not clear 5% |
| Alpha models overfit ~20 independent weather years | early stopping on the prior year, strong regularization, promotion only on the specialist's test |
| Pantheon invents numbers | the filter at training time, DPO pairs, and the post-processor at serving time |
| Pantheon serving cost | 3B fallback on CPU; the untuned base behind the same tools as the zero-cost fallback |
| MODIS pull takes days | Eta is last; everything else is designed to run without it and re-run with it |

---

## 10. What "the full vision" looks like when done

Every layer in the app for 2026–2028 comes from a model that beat a named baseline on ten held-out years, or from that baseline labeled as such. The drought map, soil moisture and yield nowcast move day by day past 2025. Insurance risk and planted acres are layers. The registry says, for every layer, which model serves it and how it tested; BENCHMARKS.md is generated from that. Eight Alpha models run beside the specialists and take over where they win. A farmer types a question into the app or an assistant, Pantheon calls the right models, and every number in the answer traces to a model card.
