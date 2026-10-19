# Every data point Agrigine keeps, and how each one is predicted

An audit of the whole dataset, field by field: what it is, how complete it is, whether a model uses it as an
input or predicts it as a target, how the app serves it, and which model group ([GROUPS.md](GROUPS.md)) owns it.

**Measured, not remembered.** Every coverage number below was computed from `data/national/` on 2026-10-19 with a
read-only script; the diagnostics in [What the data says about predictability](#what-the-data-says-about-predictability)
come from the same pass. Re-measure after a pipeline run before trusting a number here.

**Scope of the data:** 3,109 counties (lower 48 + DC, 49 state codes), 2000–2025, six crops (corn, soybeans, winter
wheat, grain sorghum, upland cotton, rice).

**How much there is.** The app serves **249 county-level series**: 34 season fields × 6 crops (204), 32 county-wide
season fields, and 13 daily channels — plus 1,357 weekly drought maps, every storm report and every insurance row.
`agrigine/lib/metrics.ts` turns those into **63 map layers**, of which **4 are predicted** (`pFrost`, `pDrought4`,
`pDrought8`, `pYield`). Underneath, 10 parquet tables hold **~120 distinct field definitions**.

**The headline of this audit:** of the 249 series the app serves, 2 are predicted by a model that was tested against
a baseline (`pDrought4`/`pDrought8`), 1 is predicted by a model that beats its baseline for one crop out of four
(`pYield`), 1 is a climatological risk curve (`pFrost`), and **the remaining ~245 are extended past 2025 by a flat
county average, a median, or the last value, with no test and no baseline** — or not extended at all. Four of the six
crops have no in-season model; cotton and rice have no model of any kind. The field-by-field tables below say which
is which in the *Predicted today* column, and [GROUPS.md](GROUPS.md) proposes what each one should get instead.

Legend for *Role*: **in** = model input only, **target** = predicted, **both**, **—** = neither (identifiers, labels).
*Predicted today* describes what the 2026–2028 files actually contain, per `notebooks/Agrigine_2026_2028.ipynb`
(the `future.json` writer) and `notebooks/Agrigine_Daily_Predictions.ipynb` — written for the four-state hackathon
data and **not yet re-run nationally**, so in the shipped app these layers are empty.

---

## A. County constants — `counties/counties.parquet`, `soil/soil_county.parquet`

Grain: one row per county. 3,109 counties; soil covers 3,072 of them (**37 counties have no SSURGO summary**).

| Field | Unit | Coverage | Role | App | Predicted today | Group |
|---|---|---|---|---|---|---|
| `fips` | 5-digit text | 100% | — | join key everywhere | — | — |
| `county`, `state`, `state_name` | text | 100% | in (state as a category) | names, search | — | — |
| `lon`, `lat` | degrees | 100% | in | globe placement, POWER/MODIS sampling | unchanged | — |
| `land_km2` | km² | 100% | in | per-area normalisation | unchanged | — |
| `aws_100cm_mm` | mm plant-available water to 100 cm | 3,071 counties | in | layer `aws` | unchanged | 1–10 (input) |
| `droughty_pct` | % of county in drought-prone soil | 3,071 counties | in | layer `droughty` | unchanged | 1–10 (input) |
| `nccpi_corn`, `nccpi_soy`, `nccpi_sg`, `nccpi_cotton` | 0–1 productivity index | 3,070 counties | in | layer `nccpi` (per crop) | unchanged | 1, 6, 8 (input) |

Soil is a constant by construction: SSURGO is one survey, not a time series. It is never a target, and "unchanged"
is the right answer rather than a missing model.

## B. Daily county series — `weather/daily_<year>.parquet`, `power/daily_<year>.parquet`

Grain: one row per county × day, 9,497 days (2000-01-01 → 2025-12-31). Weather covers 3,107 counties
(**2 counties have no nClimGrid series**); POWER covers all 3,109. Both are ~100% complete within those counties,
every year sampled (2000, 2020, 2025 checked).

| Channel | Source field | Unit | Role | App layer | Predicted today | Group |
|---|---|---|---|---|---|---|
| `tmax` | `weather.tmax_c` | °C | both | `dTmax`, `dHighAnom` | normal + faded Dec 31 departure | 11 |
| `tmin` | `weather.tmin_c` | °C | both | `dTmin` | same | 11 |
| `pcpn` | `weather.pcpn_mm` | mm/day | both | `dRain` | same | 11 |
| `rain7` | derived: 7-day sum | mm | both | `dRain7` | same | 11 |
| `rain30` | derived: 30-day sum | mm | both | `dRain30Anom` | same | 11 |
| `dry` | derived: days since ≥1 mm | days | both | `dDry` | same | 11 |
| `vpd` | `power.vpd_kpa` | kPa | both | `dVpd` | same | 11 |
| `et0` | `power.et0_mm` (FAO-56) | mm/day | both | `dEt0` | same | 11 |
| `srad` | `power.srad_wm2` | Wh/m²/day | both | `dSrad` | same | 11 |
| `wind` | `power.wind_ms` | m/s | both | `dWind` | same | 11 |
| `rh` | `power.rh_pct` | % | both | `dRh` | same | 11 |
| `wb30` | derived: 30-day rain − ET0 | mm | both | `dWb30`, `dWbAnom` | same | 11 |
| `soil` | `power.soil_wetness_pct` | % root-zone wetness | both | `dSoil`, `dSoilAnom` | same | 11 |
| `dGdd`, `dHot` | derived cumulative from `tmax`/`tmin` | GDD, days | in | `dGdd`, `dHot` | follow the channels | 6 (input) |

Every one of these is also an input to groups 5 and 6 (in-season weather, drought onset). The 2026–2028 values are
the only "predicted" daily numbers that were ever tested: the fade beat plain normals by 69% for soil moisture in
month 1 and ~30% for 30-day rain, and gained nothing for single-day weather, which is why single days are just the
normal.

## C. Weekly drought — `drought/drought_weekly.parquet`

Grain: county × U.S. Drought Monitor week. 4,218,913 rows, 1,357 weeks (2000-01-04 → 2025-12-30), all 3,109
counties, 100% complete. **15.0% of county-weeks are in D2+ on more than 1% of the county** — the base rate the
drought classifier has to beat.

| Field | Unit | Role | App layer | Predicted today | Group |
|---|---|---|---|---|---|
| `none_pct`, `D0`–`D4` | % of county area (cumulative) | both | `dSev` (worst level > 1%) | level most often seen at the faded DSCI | 5 |
| `dsci` | 0–500 | both | `dDsci` | faded from the Dec 30, 2025 value to the weekly normal | 5 |
| derived `P(D2+ in 4 / 8 weeks)` | probability | target | `pDrought4`, `pDrought8` | **gradient boosting classifier** (the one tested, skilful model) | 5 |

## D. County-wide season fields — `season/freeze.parquet`, `season/monthly.parquet`, `modis/`

Grain: county × year (freeze, monthly) or county × year and county × 16-day composite (MODIS). These are the 32
`COMMON_FIELDS` of `season/common.bin`.

| Field | Unit | Coverage | Role | App layer | Predicted today | Group |
|---|---|---|---|---|---|---|
| `last_spring_freeze_doy` | day of year | 98.1% of county-years, 3,096 counties | both | `lastFreeze`, `frostFree` | 26-year **median**, repeated | 7 |
| `first_fall_freeze_doy` | day of year | 96.7%, 3,092 counties | both | `firstFreeze`, `frostFree` | 26-year median, repeated | 7 |
| derived frost-risk curve, safe planting date | % of years, date | 3,016 counties freeze in ≥80% of springs | target | `pFrost`, profile | 26 years of the county's own freeze dates (no fit) | 7 |
| `spring_rain_mm` | mm, Apr–May | 100%, 3,109 counties | both | `springRain` | 26-year mean, repeated | 3 |
| `rain_m1`…`rain_m12` | mm | 100% | both | profile charts | 26-year monthly mean, repeated | 3 |
| `tmax_m1`…`tmax_m12` | °C | 99.6%, 3,098 counties | both | profile charts | 26-year monthly mean, repeated | 3 |
| `ndvi_mean`, `ndvi_max`, `evi_mean`, `ndvi_anomaly_pct`, `peak_ndvi_doy` | index, day of year | **not pulled yet** (see below) | both | `ndvi`, `ndviAnom`, `peak` | `ndvi_max`/`evi_mean` from a season forecast; the rest county mean/median | 8 |

**MODIS is missing from this container, and the pull is slower than the docs imply.** `data/national/modis/` does
not exist. `pipeline/modis.py` was started here on 2026-10-19 at 18:19 and had cached **4 of 3,109 counties after
ten minutes of fetching** (~24 counties/hour, with the ORNL subsets API already returning retryable connection
errors). At that rate the national pull is **≈ 5 days**, not the "many hours" `pipeline/README.md` promises, and
the per-county caches run ~3.2 MB each, so about **10 GB of raw cache**. It is resumable, so it can be left to run.

Two consequences: group 8 cannot be measured or trained until the data lands, and the pull itself deserves a
decision of its own — whether to keep sampling a 9 × 9 km box at the county centroid (which is what `modis.py`
does, and is "greenness near the county's centre", not a county mean) or move to a bulk source such as AppEEARS
county subsets, which would also fix the sampling.

## E. Season fields per county × crop — `season/season.parquet`, `nass/nass_county.parquet`

Grain: county × crop × year, limited to county-crop pairs NASS has ever reported: **203,892 rows, 2,567 counties,
21 columns**. These are the 34 `CROP_FIELDS` of `season/<crop>.bin`, written once per crop.

Reported yields, by crop:

| Crop | County-seasons with a yield | Counties | With a trend anomaly |
|---|---|---|---|
| corn | 42,750 | 2,321 | 40,622 |
| soybeans | 36,599 | 1,923 | 35,145 |
| winter wheat | 30,359 | 2,104 | 27,227 |
| upland cotton | 9,122 | 580 | 8,245 |
| grain sorghum | 7,396 | 802 | 5,476 |
| rice | 1,864 | 112 | 1,730 |

**128,090 reported county-crop-seasons in all**; NASS also marks 8,332 *not reported* and 3,495 *suppressed*, and
63,975 rows carry weather but no yield record. Units differ by crop (bu/ac for corn, soybeans, wheat, sorghum;
lb/ac for cotton and rice), so **nothing may be pooled across crops without standardising** — the `yield_per_acre`
column spans 0 to 11,110.

| Field | Unit | Coverage (of 203,892 rows) | Role | App layer | Predicted today | Group |
|---|---|---|---|---|---|---|
| `yield_per_acre` | bu/ac or lb/ac | 62.8% | target | `yield` | season forecast winner (county trend for corn/soy/wheat; GB/NN for sorghum); **no model for cotton, rice** | 1 |
| `yield_anomaly_pct` | % vs 2000–2025 OLS trend | 58.1% | both | `anom` | from the forecast vs the trailing trend | 1 |
| `yield_irrigated`, `yield_non_irrigated` | bu/ac or lb/ac | 31,787 / 14,140 practice rows; 7,242 irrigated county-crop pairs in 2,610 counties | both | profile | **last value**, repeated | 1 |
| `irrigated_share` | 0–1 of harvested acres | as above | both | `irr` | last value, repeated | 2 |
| `acres_planted` | acres | 62.8% | target | — | mean of the last 3 reported | 2 |
| `acres_harvested` | acres | 68.4% (99.6% of NASS rows) | target | `acres` | mean of the last 3 reported | 2 |
| `production` | bu / 480-lb bales / cwt | 66.7% | derived | `prod` | **not extended at all** — the app shows no production after 2025 | 2 (derived) |
| `status` | reported / not_reported / suppressed | 100% | — | shows `r`/`n`/`s`/`p` | set to `p` where a yield was predicted | — |
| `precip_mm` | mm over the crop's window | 99.0% | both | `rain` | 26-year county mean | 3 |
| `precip_anomaly_pct` | % vs the county's own mean | 99.0% | both | `rainAnom` | **hard-coded 0** | 3 |
| `tavg_c` | °C | 99.0% | both | `tavg` | 26-year county mean | 3 |
| `gdd` | growing degree days, crop base/cap | 99.0% | both | `gdd` | 26-year county mean | 3 |
| `extreme_heat_days` | days Tmax ≥ 35 °C | 99.0% | both | `heat` | 26-year county mean | 3 |
| `hot_nights` | nights Tmin ≥ 22 °C | 100% | both | `hotNights` | 26-year county mean | 3 |
| `flowering_heat_days` | days Tmax ≥ 32 °C in the flowering month | 100% | both | `floweringHeat` | 26-year county mean | 3 |
| `longest_dry_spell_days` | days | 100% | both | `drySpell` | 26-year county mean | 3 |
| `heavy_rain_days` | days ≥ 25 mm | 100% | both | `heavyRain` | 26-year county mean | 3 |
| `max_drought_severity` | 0–5 | 100% | both | `sev` | 26-year **median** | 4 |
| `weeks_in_d2_plus` | weeks | 100% | both | `wk` | 26-year mean | 4 |
| `mean_dsci` | 0–500 | 100% | both | `dsci` | 26-year mean | 4 |
| `ins_0`…`ins_7` (8 cause groups) | USD paid | see §F | target | `insTotal`, `insPerAcre`, `insDrought`, `insCause` | **2016–2025 mean**, repeated; rows under $1 dropped | 9 |
| `storm_0`…`storm_4` (hail, wind, tornado, flood, other) | count in the crop's season | see §F | target | `hail`, `wind`, `tornado`, `floods`, `storms` | 26-year mean count | 10 |
| `storm_damage` | USD crop damage in season | see §F | target | `cropDamage` | 26-year mean | 10 |
| in-season `% vs trailing trend` (derived daily) | % | corn 3,591 / soy 3,152 / wheat 1,074 / sorghum 264 county-seasons on four-state data | target | `pYield` | **gradient boosting**, beats the trend for soybeans only; corn/wheat/sorghum labelled experimental; **cotton and rice have none** | 6 |

## F. Event-level tables

### `insurance/cause_of_loss.parquet` — RMA cause of loss

1,509,788 rows, grain county × crop × crop year × cause × month of loss. 153,793 county-crop-years across 2,228
counties, 2000–2025; `loss_month` is present on 100% of rows (0 means unstated).

| Field | Role | Notes |
|---|---|---|
| `cause`, `cause_group` | in / grouping | 8 groups; row counts: wet 491,922, drought 375,668, price 165,363, other 144,348, heat 130,067, hail 80,112, freeze 67,997, wind 54,311 |
| `indemnity_usd` | target | the money; see the distribution below |
| `policies_indemnified` | in | exposure, useful as a denominator |
| `loss_month` | both | drives the `insMonth` layer; predicted today as a 2016–2025 monthly mean |

Across the 128,094 county-crop-years that actually planted the crop, **86.6% have some payout**, but each cause is
sparse and the money is extremely concentrated — the top 1% of rows hold **27.9% of all dollars**:

| Cause group | Years with $0 | Mean USD | p90 USD | Max USD | Share of all dollars |
|---|---|---|---|---|---|
| drought | 38.3% | 421,183 | 663,523 | 134.7 M | 40.7% |
| wet | 30.0% | 278,671 | 536,268 | 69.5 M | 26.9% |
| other | 56.8% | 87,850 | 71,663 | 145.4 M | 8.5% |
| heat | 68.7% | 69,943 | 63,318 | 103.4 M | 6.8% |
| hail | 76.4% | 63,191 | 43,580 | 55.4 M | 6.1% |
| price | 59.6% | 62,833 | 60,653 | 47.9 M | 6.1% |
| wind | 81.7% | 29,437 | 10,832 | 48.0 M | 2.8% |
| freeze | 81.9% | 21,890 | 8,876 | 24.1 M | 2.1% |

Payout **per planted acre** (the scale-free target group 9 should use): median $6.48, p90 $58.76, max $13,532.
`price` is a market loss, not crop damage, and belongs in its own target rather than in a damage total.

### `storms/storm_events.parquet` — NOAA Storm Events, county-filed only

935,260 rows, 28 event types, 3,159 distinct FIPS — **50 beyond the 3,109-county list** (they are dropped on join).
76,799 county-years carry at least one report (median 9, max 285).

| Field | Coverage | Role | Notes |
|---|---|---|---|
| `type` | 100% | both | Thunderstorm Wind 406,181; Hail 295,600; Flash Flood 95,245; Flood 49,285; Tornado 37,265; then Heavy Rain, Lightning, Funnel Cloud, … folded into "other" |
| `magnitude`, `magnitude_type` | 73.7% | in | hail size / wind speed; **not a target** — single-event size is not forecastable |
| `crop_damage_usd` | 65.4% non-null | target | **positive in only 7,817 of 76,799 county-years, and the top 1% of county-years hold 90% of all dollars** |
| `property_damage_usd` | 71.5% | in | not shown as a crop layer |
| `date`, `lat`, `lon`, `event_id` | 100% | — | placement and identity |
| derived 7-day report count | — | target | layer `dStorms7`; its own unit string says that **after 2025 it shows the 2000–2025 average for those calendar dates**, so the only "predicted" storm layer is explicitly a climatology — group 10 |

### `cities/cities.parquet`

19,299 places, all with a population estimate (city 10,051, town 4,299, village 3,708, place 1,241). Used for
search and the globe's city dots, and to turn a farm's location into a county (`agrigine/lib/farmmodel.ts`).
Never a target.

## G. Farm records (per user, in Supabase)

Uploaded by farmers through `/data`, read by `agrigine/lib/farmcsv.ts` and modelled in the browser by
`agrigine/lib/farmmodel.ts`: farm, field, crop, year, acres, yield. The only per-user data points, the only models
fitted at request time, and group 12.

---

## What the data says about predictability

Measured over all county × crop × year rows (pooled crops where units allow), this is the evidence the grouping in
[GROUPS.md](GROUPS.md) rests on. *Between-county* is the share of total variance that is just which county it is
(high = the county average is a strong baseline). *Lag-1* is the within-county year-to-year autocorrelation of the
de-meaned value (how much last year tells you about this year). *Trend R²* is the share of within-county variance a
straight line in year explains.

| Field | n | Between-county | Lag-1 | Trend R² | Per decade |
|---|---|---|---|---|---|
| `yield_per_acre` (pooled) | 128,090 | 0.987 | 0.433 | 0.040 | +27.7 |
| `acres_planted` | 128,094 | 0.961 | **0.670** | 0.008 | +1,342 ac |
| `acres_harvested` | 139,367 | 0.862 | 0.080 | 0.001 | +805 ac |
| `production` | 135,921 | 0.948 | 0.508 | 0.081 | — |
| `yield_anomaly_pct` | 118,445 | 0.002 | **0.010** | 0.000 | ~0 |
| `tavg_c` | 201,788 | 0.985 | 0.117 | 0.115 | +0.34 °C |
| `gdd` | 201,788 | 0.984 | 0.139 | 0.123 | +54.8 |
| `hot_nights` | 203,892 | 0.899 | 0.316 | 0.071 | +2.7 nights |
| `extreme_heat_days` | 201,788 | 0.753 | 0.173 | 0.002 | +0.5 |
| `precip_mm` | 201,788 | 0.724 | 0.018 | 0.001 | +6.5 mm |
| `precip_anomaly_pct` | 201,788 | 0.000 | **0.001** | 0.000 | ~0 |
| `flowering_heat_days` | 203,892 | 0.799 | 0.019 | 0.000 | −0.1 |
| `longest_dry_spell_days` | 203,892 | 0.684 | −0.060 | 0.000 | +0.2 |
| `heavy_rain_days` | 203,892 | 0.549 | −0.011 | 0.003 | +0.2 |
| `mean_dsci` | 203,892 | 0.157 | 0.192 | 0.003 | −6.6 |
| `weeks_in_d2_plus` | 203,892 | 0.193 | 0.208 | 0.000 | −0.2 |
| `max_drought_severity` | 203,892 | 0.151 | 0.145 | 0.001 | +0.06 |
| `last_spring_freeze_doy` | 79,258 | 0.811 | 0.044 | 0.002 | −0.7 d |
| `first_fall_freeze_doy` | 78,132 | 0.721 | 0.014 | 0.033 | **+2.8 d** |
| `spring_rain_mm` | 80,834 | 0.427 | −0.034 | 0.025 | +15.6 mm |
| insurance $ per planted acre | 128,094 | 0.302 | 0.197 | 0.007 | +$12.8 |
| storm reports per county-year | 76,799 | 0.503 | 0.165 | 0.004 | +0.7 |
| storm crop damage USD | 76,799 | **0.056** | −0.019 | 0.000 | — |

Yield, per crop (within county, so the units question doesn't arise):

| Crop | n | Lag-1 | Trend R² | Per decade |
|---|---|---|---|---|
| corn | 42,750 | 0.362 | 0.285 | +20.2 bu/ac |
| soybeans | 36,599 | 0.390 | 0.331 | +6.3 bu/ac |
| winter wheat | 30,359 | 0.178 | 0.148 | +6.3 bu/ac |
| sorghum | 7,396 | 0.128 | 0.046 | +5.9 bu/ac |
| cotton | 9,122 | 0.295 | 0.213 | +115.7 lb/ac |
| rice | 1,864 | 0.493 | 0.369 | +592 lb/ac |

Six things follow, and they drive the grouping:

1. **Yield is a trend plus noise.** Once the county trend is removed, next year's yield anomaly is uncorrelated with
   this year's (lag-1 = 0.01). No feature set recovers a season of weather that hasn't happened, so a year-ahead
   model cannot beat the trend by much — exactly what the four-state backtest found. Season-ahead yield work should
   go into *better trends and honest ranges*, not fancier regressors.
2. **Acreage is persistent** (lag-1 = 0.67). A last-value baseline is strong, a county mean is weak, and the real
   test for group 2 is beating persistence — not the mean the app currently uses.
3. **Temperature-like fields carry a warming trend** (`tavg` trend R² 0.115, `gdd` 0.123, `hot_nights` 0.071,
   first fall freeze +2.8 days/decade). A flat 26-year mean — what the app ships today — is biased against it.
   This is the one place where season-climate modelling should pay.
4. **Rainfall and dry spells have no memory at all** (lag-1 ≈ 0, trend ≈ 0). Climatology is the honest answer;
   group 3 should prove that and stop there rather than pretending otherwise.
5. **Drought is mostly a year effect** (between-county 0.15–0.19) with real short-run memory (lag-1 ≈ 0.2). That is
   why the 4- and 8-week classifier is the one model with large measured skill, and why the season-level drought
   fields need their own group with a weaker claim.
6. **Storm crop damage is nearly all noise** (between-county 0.056, lag-1 −0.02, top 1% of county-years = 90% of
   dollars). Group 10 should expect to lose to a county rate, and say so; insurance per acre is a little better
   (between-county 0.30, lag-1 0.20) and worth a real attempt.

## Deliberately not predicted

| Data point | Why |
|---|---|
| Soil (`aws_100cm_mm`, `droughty_pct`, NCCPI) | one SSURGO survey, not a time series |
| `lon`, `lat`, `land_km2`, names | geography |
| Individual storm events, `magnitude` | a single hailstone's size on a date years out is not a forecastable quantity |
| `property_damage_usd` | not an agricultural outcome; kept as an input only |
| City populations | Census estimates, not modelled here |
| `status` | a NASS reporting fact, not an outcome (though *whether* a county will be suppressed is a real nuisance for training; see group 1's leakage note) |
| Single-day weather beyond ~1 month | measured: the fade gains nothing over the normal, so the normal is served |

## Gaps this audit turned up

1. **MODIS greenness is absent** from `data/national/`, so three app layers (`ndvi`, `ndviAnom`, `peak`) have no
   data and group 8 cannot be trained. The pull is a multi-day job at the observed rate.
2. **Production is never extended past 2025** — the `future.json` writer has no `pd` field, so the `prod` layer
   simply stops. It should be derived from predicted yield × predicted harvested acres (group 2).
3. **`precip_anomaly_pct` is hard-coded to 0** for 2026–2028, which asserts every future season is exactly normal.
   Defensible for rain (see point 4 above), but it should be stated as the climatology baseline, not a prediction.
4. **37 counties have no soil summary and 2 have no daily weather**, so any model using them as inputs needs a
   missing-value path (gradient boosting handles gaps natively; the MLP path needs imputation + indicators).
5. **50 storm FIPS fall outside the county list** and are silently dropped; worth logging rather than discarding.
6. **Irrigation is recorded but never used as a model input**, although `README.md` itself names it as the next
   step for in-season yield. Group 6 adds it.
7. **The notebooks cannot be re-run**: they read `data/processed/derived/*.csv`, `data/counties.geojson` and the
   old single app bundle (`bundle['nWeeks']`, `c['d']`), none of which the national pipeline writes.

---

## Appendix: every app field code, mapped

The app stores season fields under two-letter codes (`pipeline/build_app.py`: `CROP_FIELDS`, `COMMON_FIELDS`), and
`future.json` extends them by code. This is the full map, so the audit above can be checked field by field against
the files the browser actually downloads.

**`season/<crop>.bin` — 34 codes, written once per crop (204 series):**

| Code | Column | Group | Code | Column | Group |
|---|---|---|---|---|---|
| `y` | `yield_per_acre` | 1 | `hn` | `hot_nights` | 3 |
| `a` | `yield_anomaly_pct` | 1 | `fh` | `flowering_heat_days` | 3 |
| `ap` | `acres_planted` | 2 | `dry` | `longest_dry_spell_days` | 3 |
| `ah` | `acres_harvested` | 2 | `hr` | `heavy_rain_days` | 3 |
| `pd` | `production` | 2 (derived) | `sh` | `irrigated_share` | 2 |
| `pr` | `precip_mm` | 3 | `yi` | `yield_irrigated` | 1 |
| `pa` | `precip_anomaly_pct` | 3 | `yn` | `yield_non_irrigated` | 1 |
| `tv` | `tavg_c` | 3 | `i0`–`i7` | `ins_0`–`ins_7` (drought, heat, wet, hail, wind, freeze, price, other) | 9 |
| `ht` | `extreme_heat_days` | 3 | `s0`–`s4` | `storm_0`–`storm_4` (hail, wind, tornado, flood, other) | 10 |
| `gd` | `gdd` | 3 | `sd` | `storm_damage` | 10 |
| `sv` | `max_drought_severity` | 4 | | | |
| `wk` | `weeks_in_d2_plus` | 4 | | | |
| `ds` | `mean_dsci` | 4 | | | |

**`season/common.bin` — 32 codes, county-wide:**

| Code | Column | Group |
|---|---|---|
| `nm`, `nx`, `em`, `na`, `pk` | `ndvi_mean`, `ndvi_max`, `evi_mean`, `ndvi_anomaly_pct`, `peak_ndvi_doy` | 8 |
| `ls`, `ff` | `last_spring_freeze_doy`, `first_fall_freeze_doy` | 7 |
| `sr` | `spring_rain_mm` | 3 |
| `mp1`–`mp12` | `rain_m1`–`rain_m12` | 3 |
| `mx1`–`mx12` | `tmax_m1`–`tmax_m12` | 3 |

**`daily/<year>/<channel>.bin` — 13 channels:** `tmax`, `tmin`, `pcpn`, `rain7`, `rain30`, `dry`, `vpd`, `et0`,
`srad`, `wind`, `rh`, `wb30`, `soil` — all group 11 (§B).

**`predict/` — what the prediction files hold today:** 6 daily channels (`yield_C`, `yield_S`, `yield_W`,
`yield_G` from group 6; `drought_4w`, `drought_8w` from group 5) and 8 static channels (`frost_spring`,
`frost_fall` from group 7; `tmax_p10/p50/p90`, `rain30_p10/p50/p90`, the typical-weather percentiles, group 11).
No prediction channel exists for cotton or rice.

**`future.json` keys** (`Agrigine_2026_2028.ipynb`): `d` (per-crop season fields incl. `trend`), `ir` (irrigation),
`md` (MODIS), `mp`/`mx` (monthly), `sw` (derived season weather), `fz` (freeze), `stm` (storms), `ins`/`insm`
(insurance by cause and by month), `wkc` (the faded weekly drought map). Every one is covered by a row above;
`pd` (production) has no key, which is gap 2 in the list above.
