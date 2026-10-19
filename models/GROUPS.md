# Model groups: every data point grouped onto a target family

[INVENTORY.md](INVENTORY.md) lists every data point and what predicts it today. This document groups those data
points into **12 model groups** and fixes, for each one, the target definition, the baseline it must beat, the
split, the metric and the model family.

## Why group at all, and why on these lines

The current modelling picked 13 season targets by hand and left ~245 of the app's 249 series to a flat county
average. Adding more hand-picked targets would not fix that; what fixes it is grouping every data point by the four
things that actually decide how it must be modelled:

1. **Row grain** — county × year, county × crop × year, county × day, county × crop × day. The grain decides what
   one training row is, and therefore what leakage looks like.
2. **Target distribution** — continuous and trend-dominated (yield), persistent and positive (acres), near-white
   noise around a climatology (rainfall), a bounded count (weeks in D2+, storm reports), a probability (drought
   onset), a date (freeze), or zero-inflated and heavy-tailed money (insurance, storm damage). The distribution
   decides the loss function, not taste.
3. **Horizon** — days out, one season, or three seasons. A field can appear in two groups at two horizons
   (drought does: group 4 at season scale, group 5 at 4–8 weeks) and that is a feature, not duplication.
4. **The baseline a user would otherwise rely on** — what the app shows if the model loses. The county's own
   average, the trend, the last value, the usual rate for the month, the calendar-day normal.

One group = one row builder, one split rule, one leakage rule, one metric, one comparison table, one
keep-or-fall-back decision. That is what makes the result reviewable: 12 tables instead of 249 unexamined series.

## The rules every group obeys

- **Rolling-origin backtest.** Each test year 2016–2025 is predicted by a model trained only on rows whose answer
  was already known before that year. Scores pool over the ten years. Groups 7 and 11 use the fixed splits noted in
  their sections because their target is a distribution, not a row.
- **A baseline is mandatory**, and it is the thing the app would otherwise show.
- **Skill** = 1 − error(model) / error(baseline), on the group's metric.
- **Keep the model only if skill ≥ 5%** (the repo's existing `MIN_GAIN = 0.05`). Otherwise the app serves the
  baseline and labels it as such. A group that loses everywhere is a published result, not a failure to hide.
- **Per crop, never pooled across crops** wherever a crop appears: units differ (bu/ac vs lb/ac) and so do seasons.
- **Missing stays missing.** Gradient boosting takes gaps natively; the MLP path gets median imputation plus
  missing-indicator columns, as it does today.
- **One seed** (`random_state=0`) so a re-run reproduces the numbers.
- **Every group reports a per-county fallback count** — how many counties fell back to the baseline for want of
  history — because that is what a farmer in a thin county actually gets.

## Shared feature blocks

Groups draw on the same six blocks, so they are built once and reused rather than re-derived per model:

| Block | Contents | Used by |
|---|---|---|
| **S — static place** | soil water storage, drought-prone share, the crop's NCCPI, lat/lon, land area, state as a category | all |
| **L — lagged target** | the target at T, T−1, T−2; the place's expanding mean and its count; the trailing OLS trend (≥ 6 reported seasons within 15) and its slope | 1, 2, 3, 4, 8, 9, 10 |
| **C — climatology and anomaly** | the county's calendar-day or seasonal normal, smoothed ±7 days, and the departure from it | 3, 5, 6, 7, 11 |
| **W — season-to-date weather** | rain, GDD, heat days, hot nights, 30-day high / rain / water-balance / VPD departures, soil moisture and its departure, each as of day *d* | 5, 6 |
| **D — drought state** | DSCI now, D2+ share now, 28-day DSCI change, season-to-date mean DSCI and weeks in D2+ | 4, 5, 6, 9 |
| **U — land use** | planted and harvested acres, harvest ratio, irrigated share, the county's crop mix | 1, 2, 6, 9, 10 |

---

## 1. `crop_yield` — what a season yields

| | |
|---|---|
| **Grain** | county × crop × year, horizons h = 1, 2, 3 |
| **Targets** | `yield_per_acre`, `yield_irrigated`, `yield_non_irrigated`, and the derived `yield_anomaly_pct` (6 crops × 3 horizons) |
| **Modelled form** | % above or below the county's **trailing** trend (fitted to ≤ 15 earlier reported seasons, ≥ 6 of them), so the trend is known at the origin and the target is unit-free and comparable across counties |
| **Features** | S + L + U, plus season drivers at T and T−1 (season rain, temperature, heat days, mean DSCI, soil moisture, greenness when group 8 exists) |
| **Baselines** | the county's expanding mean, **and** the trailing trend — the trend is the one to beat, since it is what the app shows |
| **Candidates** | ridge on year + county one-hot (shared slope, per-county level); `HistGradientBoostingRegressor`; a small MLP; `quantile` gradient boosting at q10/q90 for the 80% range |
| **Metric** | MAE in the crop's own units, pooled over 2016–2025; plus coverage of the 80% range (should be ≈ 80%) |
| **Split and leakage** | train on rows whose answer year ≤ Y − h; inputs only from origin T ≤ Y − h; the trailing trend uses seasons < Y only. NASS sometimes suppresses a county-year *after* the fact — a suppressed answer is dropped from both training and test, never imputed |
| **Expected result** | small. Within-county lag-1 of the yield anomaly is 0.010 and its trend R² is 0.000 ([INVENTORY.md](INVENTORY.md#what-the-data-says-about-predictability)): once the trend is out, next season is noise. Most crops and horizons should land on the trailing trend with an honest range; the work that pays here is a **better trend** (robust slope, shrinkage toward the state slope for thin counties) and a **calibrated interval**, not a bigger model |
| **If it loses** | serve the trailing trend, labelled as the trend, with the q10–q90 range from backtest residuals |
| **Cost** | cheap: ~128k rows, 6 crops × 3 horizons × 10 folds × 4 candidates ≈ 720 fits, minutes on 4 cores |
| **Fixes** | cotton and rice get a model for the first time; irrigated and non-irrigated yields stop being "last value" |

## 2. `crop_area` — how much gets planted and harvested

| | |
|---|---|
| **Grain** | county × crop × year, h = 1, 2, 3 |
| **Targets** | `acres_planted`, `acres_harvested`, the harvest ratio (harvested ÷ planted — the abandonment signal), `irrigated_share`. `production` is **derived** as predicted yield × predicted harvested acres, never modelled directly |
| **Modelled form** | log1p of acres (multiplicative, strictly positive, heavy right tail); logit of the two ratios |
| **Features** | S + L + U, the county's own crop mix, and the state's total acreage for that crop at T (a cheap proxy for price signals, which this dataset does not carry) |
| **Baselines** | **last reported value** (lag-1 = 0.670 — strongly persistent) and the 3-year mean, which is what the app ships |
| **Candidates** | ridge on lags; `HistGradientBoostingRegressor` on S+L+U |
| **Metric** | MAE on log1p acres, reported back in acres; MAE on the ratios |
| **Split and leakage** | as group 1 |
| **Expected result** | persistence is hard to beat on level but easy to beat on *change*; the realistic win is the harvest ratio, where drought and wet years drive abandonment and group 4's drought features carry information |
| **If it loses** | serve last value, and say "unchanged from the last reported season" |
| **Cost** | cheap; same order as group 1 |
| **Fixes** | `production` is extended past 2025 for the first time (today the layer just stops) |

## 3. `season_climate` — the season's weather, a season or more ahead

| | |
|---|---|
| **Grain** | county × crop window × year (crop windows for the per-crop fields), county × year for `spring_rain_mm`, county × month × year for the 24 monthly fields |
| **Targets** | `precip_mm`, `precip_anomaly_pct`, `tavg_c`, `gdd`, `extreme_heat_days`, `hot_nights`, `flowering_heat_days`, `longest_dry_spell_days`, `heavy_rain_days`, `spring_rain_mm`, `rain_m1…12`, `tmax_m1…12` — 33 targets |
| **Features** | S + C + L (the target's own lags and expanding mean), and the origin year, which is how a warming trend enters |
| **Baseline** | the county's climatology (expanding mean through T) — what the app ships |
| **Candidates** | climatology + year-trend ridge; `HistGradientBoostingRegressor`; counts (`extreme_heat_days`, `hot_nights`, `heavy_rain_days`, `flowering_heat_days`) with `loss='poisson'` |
| **Metric** | MAE, plus bias — a biased-low temperature forecast is the specific failure a flat mean produces |
| **Split and leakage** | as group 1; the climatology baseline is expanding (through T), never the full-record mean |
| **Expected result** | split cleanly in two, and the measurement already says which way: **temperature-like targets should win** (`tavg` trend R² 0.115 at +0.34 °C/decade, `gdd` 0.123, `hot_nights` 0.071 at +2.7 nights/decade), **rainfall-like targets should lose** (`precip_mm` lag-1 0.018, trend R² 0.001; dry spells and heavy-rain days worse). A trend term is the whole model here |
| **If it loses** | serve climatology, labelled "the county's typical season", which is honest and is what rainfall deserves |
| **Cost** | cheap: 33 targets × 3 horizons × 10 folds, minutes |
| **Fixes** | removes the hard-coded `precip_anomaly_pct = 0` and the flat-mean temperature bias |

## 4. `drought_season` — how dry the season turns out

| | |
|---|---|
| **Grain** | county × crop × year, h = 1, 2, 3 |
| **Targets** | `mean_dsci`, `weeks_in_d2_plus`, `max_drought_severity` |
| **Modelled form** | DSCI as a level; weeks as a count; severity as an ordered class 0–5 (predict the distribution, serve the median — the app colours by level) |
| **Features** | S + L + D at the origin (end-of-year drought state carries into spring) + C |
| **Baselines** | county mean (median for severity) — what the app ships; plus "same as last year" |
| **Candidates** | `HistGradientBoostingRegressor` for DSCI; `loss='poisson'` for weeks; `HistGradientBoostingClassifier` for severity, scored as an ordinal |
| **Metric** | MAE for DSCI and weeks; mean absolute level error and macro-F1 for severity; Brier for P(any D2+ week) |
| **Split and leakage** | as group 1. Drought weeks are labelled by map date, so a season's drought is fully known at its end — no label window crosses the fold boundary |
| **Expected result** | weak but real at h = 1 (lag-1 ≈ 0.19–0.21, between-county only 0.15–0.19, so year effects dominate and the county mean is a weak baseline); nothing at h = 2–3. The four-state run already showed gradient boosting at +4.8% skill for weeks at h = 1 and negative beyond |
| **If it loses** | county mean / median, labelled typical |
| **Cost** | cheap |

## 5. `drought_short` — severe drought in the next 4 and 8 weeks

The one group with large, repeatedly measured skill; it keeps its design and goes national.

| | |
|---|---|
| **Grain** | county × day, horizons 28 and 56 days |
| **Targets** | P(any Drought Monitor map in the window shows D2+ on > 1% of the county); and, new, the DSCI level at the horizon |
| **Features** | D + W + C + S + day-of-year sine and cosine (15 inputs today) |
| **Baselines** | the county's usual rate for that calendar month (from training years only) and "same as now" |
| **Candidates** | `HistGradientBoostingClassifier` for the probability, `HistGradientBoostingRegressor` for the level |
| **Metric** | Brier score and skill against the usual rate, AUC, and a reliability curve; reported for all days and separately for days **not already** in D2+ (the onsets, which is what a farmer actually asks) |
| **Split and leakage** | training rows are every 7th day up to the last day whose **whole label window** ends before the test year; for the app's historical files, leave-one-year-out with the straddling weeks dropped |
| **Expected result** | the four-state run got 87% skill vs the usual rate at 4 weeks, 78% at 8, AUC 0.93. National base rate is 15.0% of county-weeks in D2+, so the metric is well posed |
| **If it loses** | the monthly usual rate |
| **Cost** | the big one: ~3,109 counties × 1,357 weekly rows ≈ 4.2 M rows × 15 features, 20 folds. Budget hours on 4 cores; build the feature matrix once as float32 (~250 MB) and reuse it across folds |

## 6. `inseason_yield` — the season's yield, predicted every day

| | |
|---|---|
| **Grain** | county × crop × day of season, all **six** crops (today four) |
| **Target** | the season's final yield as % vs the county's trailing trend, predicted on day *d* |
| **Features** | W + D + S + U on day *d* — and **irrigated share**, which the data has and no model uses yet (`README.md` names it as the next step) |
| **Baseline** | the trailing trend alone (a 0% anomaly) |
| **Candidates** | `HistGradientBoostingRegressor(loss='absolute_error')` with **monotonic constraints** (more heat, hot nights, dry air or drought may only lower the prediction), centred so an ordinary season predicts the trend |
| **Metric** | MAE in percentage points by day of season, skill vs the trend; plus the **August 1 inspection list** — of the counties that really lost ≥ 10% vs trend, what share the model's list catches, against the same-length list of counties in D2+ |
| **Split and leakage** | train on every 7th day of seasons < Y, test on every day of season Y; the trailing trend uses seasons < Y; normals are 2000–2025 county means (a known, minor leak shared by all folds, as today) |
| **Expected result** | the four-state run beat the trend for soybeans (11% at harvest) and not for corn, wheat or sorghum, because all counties share one year's weather, so 26 seasons are ~20 independent examples. Going national multiplies counties, not years, so **expect the national run to add precision, not independence** — the honest hope is that irrigation and a wider county set lift corn above the 5% bar, and the inspection-list score (36–43% of losses caught vs 33–40% for the drought list) is the number that matters operationally |
| **If it loses** | show the trend and label the day-by-day figure experimental, as today |
| **Cost** | heavy. Build per crop, not all at once: features as `[feature, season, day, county]` would be ~1.3 TB nationally for six crops, so extract features on the fly from 9 cached `[day][county]` channel arrays (~118 MB each) and sample training days every 7th |

## 7. `phenology_frost` — freeze dates and the safe planting date

| | |
|---|---|
| **Grain** | county × year, and a per-county distribution over calendar days |
| **Targets** | `last_spring_freeze_doy`, `first_fall_freeze_doy`, frost-free length, the frost-risk curve by date, and the safe planting date (first day at ≤ 10% spring risk) |
| **Baseline** | the county's 26-year empirical quantiles — what the app ships (and the median, which is what `future.json` repeats) |
| **Candidates** | quantile gradient boosting on year + S (one fit per quantile), i.e. a climatology that is allowed to drift |
| **Metric** | the operational one the repo already uses: build the safe date on 2000–2018, count the share of 2019–2025 springs with a freeze after it, target ≤ 10%; plus pinball loss on the date quantiles |
| **Split and leakage** | fixed split (2000–2018 → 2019–2025), as today, on the 3,016 counties that freeze in ≥ 80% of springs |
| **Expected result** | the spring date barely moves (trend R² 0.002, −0.7 d/decade) but the **fall date moves +2.8 days/decade** (trend R² 0.033), so a drifting quantile should beat a flat one for fall and tie for spring. The four-state check got 9.7% late springs against a 10% target — close enough that national re-testing matters |
| **If it loses** | the empirical quantiles, unchanged |
| **Cost** | cheap |

## 8. `vegetation` — satellite greenness

| | |
|---|---|
| **Grain** | county × year (and county × 16-day composite for a nowcast) |
| **Targets** | `ndvi_mean`, `ndvi_max`, `evi_mean`, `ndvi_anomaly_pct`, `peak_ndvi_doy` |
| **Features** | S + L + W aggregated over the season |
| **Baseline** | county mean |
| **Candidates** | `HistGradientBoostingRegressor`; the composite-level nowcast is a stretch target |
| **Status** | **blocked.** `data/national/modis/` does not exist in this container; the pull is running and, at the observed rate (4 of 3,109 counties in 15 minutes), needs days. Coverage, baselines and expected skill cannot be stated until it lands — the four-state run got 16–18% skill one season ahead, which is the only number available |
| **Cost** | cheap once the data exists; the data is the expensive part |

## 9. `loss_risk` — insurance payouts, by cause

| | |
|---|---|
| **Grain** | county × crop × year, h = 1, 2, 3 |
| **Targets** | payout **per planted acre** for each of the 8 cause groups, and the damage total (the 7 groups except `price`, which is a market loss and gets its own target) |
| **Modelled form** | two stages, because the data is zero-inflated and the money is concentrated: P(any payout for this cause) × E[log1p dollars per acre given a payout]. A single `HistGradientBoostingRegressor(loss='gamma')` on positive rows is the one-stage alternative to beat |
| **Features** | S + L + D + U, and group 3's and 4's season predictions at the same horizon (a drought year is when drought payouts land) |
| **Baseline** | the county's 2016–2025 mean per cause — what the app ships |
| **Metric** | MAE on dollars per acre, AUC and Brier on the "any payout" stage, and a **decile-lift table** (do the counties we rank riskiest actually pay out?), which matters more than MAE when the top 1% of rows hold 27.9% of all dollars |
| **Split and leakage** | as group 1, on crop year. RMA revises; use the vintage as pulled and note it |
| **Expected result** | modest but real: per-acre payouts have between-county variance 0.302 and lag-1 0.197 — the most structure of any money target here. The occurrence stage should beat its base rate comfortably; the amount stage will be weak, so **report the lift table rather than claiming dollar accuracy** |
| **If it loses** | the 10-year county mean per cause, as today |
| **Cost** | moderate: 9 targets × 3 horizons × 10 folds × 2 stages |

## 10. `storms` — damaging storms in the season

| | |
|---|---|
| **Grain** | county × crop season × year |
| **Targets** | counts of hail, damaging wind, tornado, flood and other; crop damage USD |
| **Modelled form** | counts with `loss='poisson'`, with the season's length in days as an offset; damage as P(any damage) × log1p amount |
| **Features** | S + C + L (the county's own rate) + the season's predicted weather |
| **Baseline** | the county's mean rate per season — what the app ships |
| **Metric** | Poisson deviance and MAE for counts; decile lift for damage |
| **Split and leakage** | as group 1. Reports are filed by county and NOAA's reporting density changes over time, so include the origin year and treat level shifts as a known limitation |
| **Expected result** | **counts: a little** (between-county 0.503, lag-1 0.165 — mostly "this county gets hail"). **Damage: nothing.** Between-county variance is 0.056, lag-1 is −0.019, and the top 1% of county-years hold 90% of all damage dollars. The right outcome is to publish the negative result and keep the county rate |
| **If it loses** | the county mean count and mean damage, labelled an average, as today |
| **Cost** | cheap |

## 11. `daily_channels` — the 13 daily measures, days to years ahead

| | |
|---|---|
| **Grain** | county × day × channel, horizons 1–1,095 days from the origin (Dec 31 of the last data year) |
| **Targets** | all 13 app channels |
| **Modelled form** | normal for the calendar day + (departure at the origin) × fade(lag), with the fade curve measured as the correlation between a departure and the departure *L* days later, pooled over counties, forced non-increasing and cut to 0 below 0.05 |
| **Baseline** | the calendar-day normal alone |
| **Candidates** | the measured fade (today's method); AR(1) on departures per county; gradient boosting on departure + day of year, which is the first real alternative this group has had |
| **Metric** | MAE by lag bucket (days 1–30, 31–90, 91–365, 366+), against the normal |
| **Split and leakage** | origins at Dec 31 of 2015–2024, each scored over the following 365 days; fade curves are pooled over the whole record (a shared, documented leak) |
| **Expected result** | reproduces what the four-state run measured: soil moisture 69% better than normals in month 1 and 39% in months 2–3, 30-day rain and water balance ~30% in month 1, **single-day weather no better than the normal** — so single days stay the normal and the gain is confined to the slow, storage-like channels |
| **If it loses** | the normal, which is already what single-day channels get |
| **Cost** | moderate: 13 channels × 10 origins over 365 days, on `[day][county]` arrays |

## 12. `farm_models` — a farmer's own fields

| | |
|---|---|
| **Grain** | farm × crop × season, fitted **in the browser** (`agrigine/lib/farmmodel.ts`), per user |
| **Targets** | the farm's acre-weighted yield per crop and season |
| **Candidates** | *follow the county* (ratio of farm to county yield, ≥ 3 seasons), *your own trend* (least squares on year, ≥ 5), *weather-adjusted* (year + season rain anomaly ÷ 10 + weeks in D2+, ridge 1.0, ≥ 8) |
| **Baseline** | the mean of the farm's other seasons |
| **Metric** | leave-one-season-out MAE, skill vs that mean; range ± 1.28 × RMSE |
| **Expected result** | unchanged; this group works today |
| **What changes** | it is fed by group 1's county forecast and group 3's rain anomaly, so its 2026–2028 predictions inherit whatever those groups actually earn — including the fallbacks |

---

## What this grouping changes, in one table

| Group | Series it covers | Today | After |
|---|---|---|---|
| 1 `crop_yield` | 24 (4 fields × 6 crops) | 4 crops modelled, cotton and rice none, irrigated yields "last value" | all 6 crops, trailing-trend baseline, calibrated 80% range |
| 2 `crop_area` | 24 | mean of last 3; production not extended at all | persistence baseline, harvest ratio modelled, production derived |
| 3 `season_climate` | 33+ | flat 26-year mean; rain anomaly hard-coded 0 | trend term where the data supports it, climatology where it doesn't, both tested |
| 4 `drought_season` | 18 | county mean / median | tested against mean and persistence at h = 1–3 |
| 5 `drought_short` | 2 | **already modelled and skilful** | same design, national, plus the DSCI level |
| 6 `inseason_yield` | 6 | 4 crops, 1 beats the trend | 6 crops, irrigation added, inspection-list score per crop |
| 7 `phenology_frost` | 5 | empirical quantiles, median repeated | drifting quantiles tested against flat ones |
| 8 `vegetation` | 5 | county mean, 2 fields forecast | blocked on the MODIS pull |
| 9 `loss_risk` | 54 (9 × 6 crops) | 10-year mean | occurrence × amount, decile lift |
| 10 `storms` | 36 (6 × 6 crops) | county mean | counts modelled, damage expected to stay a mean — and said so |
| 11 `daily_channels` | 13 | fade, tested once on four states | fade vs AR(1) vs boosting, by lag bucket |
| 12 `farm_models` | per user | works | inherits groups 1 and 3 |

Nothing in the inventory is left without a group, and no group's claim exceeds what the measurements in
[INVENTORY.md](INVENTORY.md#what-the-data-says-about-predictability) support. Three groups (3, 10, and most of 1
beyond the trend) are expected to end in "the baseline wins" — which is the point: the app then says *typical*
instead of *predicted*, and says it because it was tested.

## Order to build in

1. **Group 1, 2, 3, 4** — one annual engine covers all four; they share the row builder and give the biggest
   coverage gain per hour of work (99 of the app's 249 series).
2. **Group 7** — cheap, self-contained, and the fall-freeze drift is a real finding.
3. **Group 5** — the one proven model; the cost is CPU, not design.
4. **Group 6** — needs group 1's trailing trends; heaviest to build.
5. **Group 9, 10** — honest risk layers, including the negative result.
6. **Group 11** — reproduce the fade benchmark nationally.
7. **Group 8** — when MODIS lands.
8. **Group 12** — rewire to the new outputs last.

[README.md](README.md) describes the package the engines live in.
