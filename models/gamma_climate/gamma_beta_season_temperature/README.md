# Gamma Beta · Season temperature

Working id: C1. Family: Gamma (Season weather). Status: **built, serving** the warming trend for season mean temperature, GDD and hot nights (where it wins by 5%); the flat mean for heat days everywhere and for cotton's temperature and GDD.

| | |
|---|---|
| Algorithm | Per county and crop window, a linear trend in year fitted on every season through the origin, extended h years. Continuous targets (season mean temperature, GDD): OLS. Day counts (extreme heat days, hot nights): a Poisson log-linear trend, fitted by Newton's method vectorized across counties. Each county's slope is shrunk toward its climate region's median slope, w = n/(n+k), k chosen per crop and target on horizon 1 from {0, 6, 12, 24, 48}. Counties with under 6 seasons get the region's slope through their mean. |
| Target | Season `tavg_c`, `gdd`, `extreme_heat_days`, `hot_nights` for each crop window at T+h, h = 1, 2, 3 |
| Grain / horizon | County × crop window × season; 1, 2, 3 seasons |
| Features | Year (the trend); climate region (the slope prior) |
| Baseline | The flat mean of every season through the origin (what the app showed for 2026–2028) |
| Test | MAE and **bias** in the target's unit, rolling origin 2016–2025, pooled over the ten years |

## Result (run 2026-10-19, 8 s)

| Crop window | Target | h | n | MAE trend | MAE flat mean | Skill | Bias trend | Bias flat mean | k | Serves |
|---|---|---|---|---|---|---|---|---|---|---|
| corn | tavg_c | 1 | 23,210 | 0.56 | 0.59 | +6% | -0.05 | -0.35 | 48 | model |
| corn | tavg_c | 2 | 23,210 | 0.55 | 0.60 | +7% | -0.06 | -0.37 | 48 | model |
| corn | tavg_c | 3 | 23,210 | 0.54 | 0.60 | +9% | -0.06 | -0.38 | 48 | model |
| corn | gdd | 1 | 23,210 | 60.95 | 66.11 | +8% | -5.55 | -43.41 | 48 | model |
| corn | gdd | 2 | 23,210 | 60.60 | 66.76 | +9% | -8.02 | -45.65 | 48 | model |
| corn | gdd | 3 | 23,210 | 59.01 | 67.02 | +12% | -8.41 | -47.36 | 48 | model |
| corn | extreme_heat_days | 1 | 23,210 | 5.06 | 4.78 | -6% | +0.58 | +0.37 | 48 | baseline |
| corn | extreme_heat_days | 2 | 23,210 | 5.49 | 4.85 | -13% | +0.84 | +0.40 | 48 | baseline |
| corn | extreme_heat_days | 3 | 23,210 | 6.12 | 4.89 | -25% | +1.64 | +0.47 | 48 | baseline |
| corn | hot_nights | 1 | 23,210 | 3.95 | 4.33 | +9% | +0.75 | -2.55 | 48 | model |
| corn | hot_nights | 2 | 23,210 | 4.03 | 4.41 | +9% | +0.99 | -2.67 | 48 | model |
| corn | hot_nights | 3 | 23,210 | 4.33 | 4.47 | +3% | +1.70 | -2.74 | 48 | baseline |
| soybeans | tavg_c | 1 | 19,230 | 0.58 | 0.61 | +6% | -0.08 | -0.41 | 48 | model |
| soybeans | tavg_c | 2 | 19,230 | 0.59 | 0.63 | +6% | -0.10 | -0.43 | 48 | model |
| soybeans | tavg_c | 3 | 19,230 | 0.58 | 0.63 | +7% | -0.11 | -0.45 | 48 | model |
| soybeans | gdd | 1 | 19,230 | 73.31 | 82.08 | +11% | -13.60 | -61.89 | 48 | model |
| soybeans | gdd | 2 | 19,230 | 74.41 | 83.76 | +11% | -17.95 | -65.00 | 48 | model |
| soybeans | gdd | 3 | 19,230 | 74.80 | 84.83 | +12% | -19.93 | -67.40 | 48 | model |
| soybeans | extreme_heat_days | 1 | 19,230 | 4.86 | 4.54 | -7% | +0.85 | +0.90 | 48 | baseline |
| soybeans | extreme_heat_days | 2 | 19,230 | 5.31 | 4.62 | -15% | +1.19 | +0.96 | 48 | baseline |
| soybeans | extreme_heat_days | 3 | 19,230 | 5.95 | 4.65 | -28% | +2.06 | +1.06 | 48 | baseline |
| soybeans | hot_nights | 1 | 19,230 | 4.24 | 4.56 | +7% | +0.85 | -2.57 | 48 | model |
| soybeans | hot_nights | 2 | 19,230 | 4.35 | 4.63 | +6% | +1.12 | -2.68 | 48 | model |
| soybeans | hot_nights | 3 | 19,230 | 4.61 | 4.70 | +2% | +1.85 | -2.75 | 48 | baseline |
| wheat | tavg_c | 1 | 21,040 | 0.71 | 0.81 | +11% | -0.28 | -0.58 | 48 | model |
| wheat | tavg_c | 2 | 21,040 | 0.75 | 0.82 | +9% | -0.33 | -0.61 | 48 | model |
| wheat | tavg_c | 3 | 21,040 | 0.71 | 0.82 | +14% | -0.33 | -0.62 | 48 | model |
| wheat | gdd | 1 | 21,040 | 150.87 | 172.29 | +12% | -50.25 | -125.93 | 48 | model |
| wheat | gdd | 2 | 21,040 | 162.14 | 177.81 | +9% | -59.61 | -131.51 | 48 | model |
| wheat | gdd | 3 | 21,040 | 161.29 | 179.22 | +10% | -61.46 | -135.11 | 48 | model |
| wheat | extreme_heat_days | 1 | 21,040 | 3.03 | 2.54 | -19% | +0.68 | -0.60 | 48 | baseline |
| wheat | extreme_heat_days | 2 | 21,040 | 3.21 | 2.52 | -28% | +1.06 | -0.62 | 48 | baseline |
| wheat | extreme_heat_days | 3 | 21,040 | 4.30 | 2.56 | -68% | +2.09 | -0.63 | 48 | baseline |
| wheat | hot_nights | 1 | 21,040 | 2.45 | 2.20 | -12% | +1.07 | -1.37 | 48 | baseline |
| wheat | hot_nights | 2 | 21,040 | 2.77 | 2.22 | -25% | +1.55 | -1.44 | 48 | baseline |
| wheat | hot_nights | 3 | 21,040 | 3.96 | 2.25 | -76% | +2.87 | -1.49 | 48 | baseline |
| sorghum | tavg_c | 1 | 8,020 | 0.57 | 0.63 | +10% | -0.12 | -0.43 | 48 | model |
| sorghum | tavg_c | 2 | 8,020 | 0.59 | 0.64 | +8% | -0.15 | -0.45 | 48 | model |
| sorghum | tavg_c | 3 | 8,020 | 0.60 | 0.65 | +8% | -0.16 | -0.47 | 48 | model |
| sorghum | gdd | 1 | 8,020 | 71.85 | 82.09 | +12% | -17.18 | -60.56 | 48 | model |
| sorghum | gdd | 2 | 8,020 | 73.85 | 83.73 | +12% | -21.62 | -63.50 | 48 | model |
| sorghum | gdd | 3 | 8,020 | 73.84 | 84.59 | +13% | -23.15 | -65.66 | 48 | model |
| sorghum | extreme_heat_days | 1 | 8,020 | 8.89 | 8.70 | -2% | +0.37 | -0.43 | 48 | baseline |
| sorghum | extreme_heat_days | 2 | 8,020 | 9.41 | 8.84 | -6% | +0.53 | -0.44 | 48 | baseline |
| sorghum | extreme_heat_days | 3 | 8,020 | 10.05 | 8.90 | -13% | +1.29 | -0.36 | 48 | baseline |
| sorghum | hot_nights | 1 | 8,020 | 5.98 | 6.52 | +8% | +0.86 | -3.71 | 48 | model |
| sorghum | hot_nights | 2 | 8,020 | 6.02 | 6.61 | +9% | +1.10 | -3.88 | 48 | model |
| sorghum | hot_nights | 3 | 8,020 | 6.41 | 6.70 | +4% | +1.91 | -4.01 | 48 | baseline |
| cotton | tavg_c | 1 | 5,800 | 0.56 | 0.58 | +4% | -0.10 | -0.37 | 48 | baseline |
| cotton | tavg_c | 2 | 5,800 | 0.58 | 0.59 | +1% | -0.12 | -0.39 | 48 | baseline |
| cotton | tavg_c | 3 | 5,800 | 0.60 | 0.59 | -1% | -0.13 | -0.40 | 48 | baseline |
| cotton | gdd | 1 | 5,800 | 82.38 | 85.49 | +4% | -11.47 | -53.97 | 48 | baseline |
| cotton | gdd | 2 | 5,800 | 83.86 | 86.54 | +3% | -14.13 | -56.48 | 48 | baseline |
| cotton | gdd | 3 | 5,800 | 85.80 | 87.12 | +2% | -14.11 | -58.31 | 48 | baseline |
| cotton | extreme_heat_days | 1 | 5,800 | 11.17 | 10.57 | -6% | +0.98 | -1.39 | 48 | baseline |
| cotton | extreme_heat_days | 2 | 5,800 | 11.66 | 10.68 | -9% | +1.26 | -1.45 | 48 | baseline |
| cotton | extreme_heat_days | 3 | 5,800 | 12.00 | 10.68 | -12% | +2.22 | -1.42 | 48 | baseline |
| cotton | hot_nights | 1 | 5,800 | 8.77 | 10.48 | +16% | +1.50 | -8.10 | 48 | model |
| cotton | hot_nights | 2 | 5,800 | 9.00 | 10.73 | +16% | +1.86 | -8.49 | 48 | model |
| cotton | hot_nights | 3 | 5,800 | 9.60 | 10.94 | +12% | +3.13 | -8.80 | 48 | model |
| rice | tavg_c | 1 | 1,120 | 0.47 | 0.53 | +11% | -0.10 | -0.27 | 12 | model |
| rice | tavg_c | 2 | 1,120 | 0.50 | 0.54 | +8% | -0.12 | -0.29 | 12 | model |
| rice | tavg_c | 3 | 1,120 | 0.47 | 0.54 | +13% | -0.12 | -0.29 | 12 | model |
| rice | gdd | 1 | 1,120 | 77.93 | 88.40 | +12% | -15.50 | -46.59 | 0 | model |
| rice | gdd | 2 | 1,120 | 80.68 | 89.81 | +10% | -18.42 | -48.66 | 0 | model |
| rice | gdd | 3 | 1,120 | 74.77 | 88.97 | +16% | -16.76 | -49.70 | 0 | model |
| rice | extreme_heat_days | 1 | 1,120 | 11.50 | 10.74 | -7% | +0.66 | -0.51 | 48 | baseline |
| rice | extreme_heat_days | 2 | 1,120 | 12.46 | 10.96 | -14% | +0.84 | -0.52 | 48 | baseline |
| rice | extreme_heat_days | 3 | 1,120 | 13.67 | 11.06 | -24% | +1.96 | -0.41 | 48 | baseline |
| rice | hot_nights | 1 | 1,120 | 8.10 | 9.46 | +14% | -0.17 | -6.48 | 48 | model |
| rice | hot_nights | 2 | 1,120 | 7.84 | 9.57 | +18% | -0.26 | -6.78 | 48 | model |
| rice | hot_nights | 3 | 1,120 | 7.49 | 9.69 | +23% | +0.10 | -7.00 | 48 | model |

**What the backtest said.** The flat mean is biased cold everywhere, by 0.3–0.6 °C and 45–135 GDD (wheat's long window compounds it), and more so the further out the horizon; the trend removes most of that bias and is worth 6–14% in MAE on temperature and GDD, growing with the horizon because the bias grows with it. The bias of the flat mean by climate region for corn (h = 1): Northwest −0.53, West −0.53, Upper Midwest −0.45, Northern Plains −0.43, Southwest −0.38, Northeast −0.35, Ohio Valley −0.33, South −0.31, Southeast −0.27 °C.

Hot nights trend the same way (the flat mean undercounts them by 2.5–8 nights) and the Poisson trend serves for every crop but wheat. Extreme heat days do not: their trend overshoots (positive bias) and loses at every horizon, so the flat mean serves. Heat days above 30–38 °C are a tail count driven by individual seasons (2011, 2012, 2022), not by the slow warming of the mean, and a log-linear line through them extrapolates the hot early-2010s.

k = 48 won almost everywhere: the region's median slope is a better forecast than a county's own 17–25-point line, and the shrinkage matters most for the counts (wheat hot nights: MAE 3.95 at k = 0, 2.45 at k = 48). Rice (112 counties) was the only case where the county's own slope won.

**Forecasts.** 44,382 rows for 2026–2028 (county × crop window × target) in `models/outputs/gamma_beta/forecast.parquet` (fips, crop, target, year, h, trend, flat_mean, served).

## Monthly targets (added 2026-10-20, PLAN § 5a #3)

County-wide, the same shrunk warming trend on each calendar month's mean daily high, and each month's rain as the record's distribution (median served, p10/p90 kept), against the flat 2000–2025 mean the app showed. One season ahead:

| Month | Monthly high: trend vs flat mean | Flat mean's bias (°C) | Monthly rain: median vs mean |
|---|---|---|---|
| Jan | −7% | −0.01 | −4% |
| Feb | −12% | −1.20 | −3% |
| Mar | −1% | −0.74 | −2% |
| Apr | −9% | +0.26 | −2% |
| May | −11% | −0.02 | −4% |
| Jun | −0% | −0.43 | +2% |
| Jul | +2% | −0.35 | +0% |
| Aug | −3% | +0.05 | −1% |
| Sep | −1% | −0.67 | +4% |
| Oct | +2% | −0.80 | +2% |
| Nov | −6% | −0.33 | +5% |
| Dec | −9% | −1.09 | +2% |

The trend that pays for the season mean does not pay for a single month: a month's mean high varies three to four times as much year to year as a season's, so extrapolating 26 noisy points adds more variance than the drift removes, even though the flat mean is biased cold in most months (Feb −1.2 °C, Dec −1.1 °C). The flat means serve for every month; the rain median ties the mean. The 2026–2028 monthly values in the app stay the means, now with a tested reason.

## Files

- `model.py`: `table`, `predict_trend`, `backtest`; the trend machinery is in `models/common/trend.py` (`ols`, `poisson`, `shrink`).
- `run.py`: `python -m models.gamma_climate.gamma_beta_season_temperature.run [--crops ...] [--horizons ...]`.
- `notebook.ipynb`: to be generated from `run.py` (pending).
