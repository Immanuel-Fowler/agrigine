# Alpha Gamma · Yield range

Working id: Y2. Family: Alpha (Crop yield). Status: **built; the county's own quantiles serve almost everywhere** (the model serves corn and cotton one season ahead).

| | |
|---|---|
| Algorithm | Quantile gradient-boosted trees (LightGBM, α = 0.1 and 0.9) with conformal calibration on the latest known year; one pair of models per crop, counties pooled |
| Target | q10 and q90 of the yield anomaly, % of the trailing trend Alpha Beta serves, at T+h, h = 1, 2, 3 |
| Grain / horizon | County × crop × season; 1, 2, 3 seasons |
| Features | L: volatility, seasons count · U: irrigated share · S: drought-prone share, soil water, NCCPI, lat, lon, climate region · horizon |
| Baseline | The county's own empirical q10/q90 of its past surprises through the origin (≥ 5 seasons, else the crop's pooled quantiles) |
| Test | Mean pinball loss over the two quantiles, rolling origin 2016–2025; realized coverage of the 80% band; band width |

## Result (run 2026-10-19, 163 s)

| Crop | h | n | Pinball model | Pinball county quantiles | Skill | Coverage model | Coverage county | Width model / county (pts) | Serves |
|---|---|---|---|---|---|---|---|---|---|
| corn | 1 | 14,109 | 4.31 | 4.55 | +5% | 0.79 | 0.83 | 44 / 53 | model |
| corn | 2 | 14,098 | 4.67 | 4.62 | -1% | 0.76 | 0.81 | 49 / 53 | baseline |
| corn | 3 | 14,085 | 5.40 | 4.90 | -10% | 0.73 | 0.78 | 59 / 53 | baseline |
| soybeans | 1 | 12,573 | 3.31 | 3.44 | +4% | 0.78 | 0.84 | 42 / 50 | baseline |
| soybeans | 2 | 12,559 | 3.80 | 3.67 | -4% | 0.75 | 0.81 | 45 / 50 | baseline |
| soybeans | 3 | 12,545 | 4.47 | 3.91 | -14% | 0.70 | 0.79 | 48 / 51 | baseline |
| wheat | 1 | 7,618 | 4.83 | 4.84 | +0% | 0.75 | 0.74 | 57 / 58 | baseline |
| wheat | 2 | 7,616 | 5.47 | 5.44 | -1% | 0.74 | 0.71 | 63 / 59 | baseline |
| wheat | 3 | 7,613 | 10.94 | 10.95 | +0% | 0.73 | 0.69 | 67 / 60 | baseline |
| sorghum | 1 | 1,210 | 7.87 | 7.64 | -3% | 0.76 | 0.73 | 93 / 84 | baseline |
| sorghum | 2 | 1,209 | 9.33 | 8.69 | -7% | 0.73 | 0.70 | 103 / 84 | baseline |
| sorghum | 3 | 1,209 | 10.28 | 9.32 | -10% | 0.73 | 0.69 | 110 / 83 | baseline |
| cotton | 1 | 3,007 | 4.32 | 4.57 | +5% | 0.78 | 0.80 | 56 / 64 | model |
| cotton | 2 | 3,003 | 23.38 | 23.38 | -0% | 0.75 | 0.78 | 57 / 64 | baseline |
| cotton | 3 | 3,001 | 12.36 | 12.22 | -1% | 0.73 | 0.76 | 62 / 65 | baseline |
| rice | 1 | 532 | 1.64 | 1.70 | +3% | 0.75 | 0.78 | 18 / 17 | baseline |
| rice | 2 | 532 | 1.80 | 1.78 | -1% | 0.73 | 0.75 | 19 / 17 | baseline |
| rice | 3 | 532 | 1.82 | 1.85 | +2% | 0.77 | 0.68 | 23 / 17 | baseline |

**What the backtest said.** Quantile trees on their own ran under-dispersed (coverage 0.54–0.67 before calibration); conformal calibration brought them to 0.73–0.79. Even so, a county's own history of surprises is as good a range as the model: the model clears the 5% bar only for corn and cotton one season ahead, ties elsewhere at h = 1, and loses at longer horizons where it keeps widening while the county quantiles already cover. So the app serves the county quantiles for most crop × horizon pairs, which is itself new: the app had no range at all before.

**What the forecast file holds.** Both bands for every county with a trend, plus `served` saying which the app shows: `models/outputs/alpha_gamma/forecast.parquet` (fips, crop, year, h, expected, model_q10_pct, model_q90_pct, county_q10_pct, county_q90_pct, served). Polk County, Iowa corn 2026: expected 216 bu/ac, range −15% to +10% (model).

**Next.** Two things might move it: the irrigated share is missing for most counties outside Nebraska (NASS publishes it thinly), so the model's best risk feature is mostly NaN; and Alpha Delta's in-season signal will matter more for the range than any static feature does.

## Files

- `model.py`: `YieldRange` (quantile LightGBM + conformal step), `baseline_quantiles`, `past_anomalies`, `rows_for`.
- `run.py`: `python -m models.alpha_yield.alpha_gamma_yield_range.run [--crops ...] [--horizons ...]`.
- `notebook.ipynb`: pending.
