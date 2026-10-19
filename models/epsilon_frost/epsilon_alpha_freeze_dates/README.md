# Epsilon Alpha · Freeze dates and safe planting

Working id: F1. Family: Epsilon (Frost and planting). Status: **built; the baseline serves.** Neither drifting variant beat the county's flat freeze-date quantiles, so the app's safe planting date and frost-free days stay the county's own record. The survival-model challenger is not built yet.

| | |
|---|---|
| Algorithm | Two candidates. `shift`: the county's flat q10/q50/q90 moved by a linear trend in the freeze date (OLS on year through the origin, slope shrunk toward the climate region's median, w = n/(n+k), k chosen on horizon 1 from {6, 12, 24, 48, ∞}). `lgbm`: quantile LightGBM (α = 0.1, 0.5, 0.9; 15 leaves, ≥ 200 rows per leaf, learning rate 0.05, 300 trees, λ = 1) on the day of year with the year as an input, the band widened by the 80% quantile of max(q10 − y, y − q90) on the latest known year in training; it replaces `shift` only where it wins by 5%. Counties with under 8 seasons of record pool their 4 nearest counties' history. |
| Target | q10/q50/q90 of `last_spring_freeze_doy` and `first_fall_freeze_doy` at T+h, h = 1, 2, 3. Safe planting date = spring q90; frost-free days = fall q10 − spring q90. |
| Grain / horizon | County × year; 1, 2, 3 years |
| Features | `shift`: the county's record and the region's slope. `lgbm`: target year, lat, lon, climate region, history q10/q50/q90, history mean, record length, neighbors' mean |
| Baseline | The county's flat empirical q10/q50/q90 through the origin |
| Test | Mean pinball loss over the three quantiles, rolling origin 2016–2025; median MAE and bias in days; coverage of q10–q90 (target 0.80); the safe-date miss share (spring: a freeze after q90; fall: a freeze before q10; target ≤ 10%) |

## Result (run 2026-10-19, 197 s)

| Freeze | h | n | Pinball shift | Pinball flat | Skill | Pinball LightGBM (conformal) | Median MAE shift / flat (d) | Median bias shift / flat (d) | Coverage shift / flat / LightGBM | Safe-date miss shift / flat | Serves |
|---|---|---|---|---|---|---|---|---|---|---|---|
| spring | 1 | 30,380 | 3.62 | 3.41 | -6% | 3.99 | 11.4 / 10.8 | +1.0 / +1.5 | 0.70 / 0.73 / 0.77 | 14.8% / 12.8% | baseline |
| spring | 2 | 30,380 | 3.73 | 3.43 | -9% | 4.32 | 11.8 / 10.9 | +1.1 / +1.5 | 0.68 / 0.72 / 0.74 | 15.7% / 13.0% | baseline |
| spring | 3 | 30,380 | 3.79 | 3.44 | -10% | 4.34 | 11.8 / 10.9 | +0.9 / +1.5 | 0.68 / 0.72 / 0.75 | 16.5% / 13.1% | baseline |
| fall | 1 | 29,793 | 3.14 | 3.06 | -3% | 3.66 | 9.7 / 9.5 | +0.5 / -2.7 | 0.70 / 0.72 / 0.81 | 14.5% / 8.2% | baseline |
| fall | 2 | 29,793 | 3.15 | 3.06 | -3% | 3.60 | 9.8 / 9.5 | +0.5 / -2.9 | 0.69 / 0.72 / 0.78 | 14.9% / 8.0% | baseline |
| fall | 3 | 29,793 | 3.14 | 3.08 | -2% | 3.66 | 9.7 / 9.5 | +0.5 / -3.1 | 0.70 / 0.72 / 0.81 | 15.2% / 8.0% | baseline |

**What the backtest said.** The drift the spec cited is real in the data: the first fall freeze moves later by a median 3.1 days per decade (81% of counties have a positive slope; region medians +2.4 to +4.8 days except the South, −0.2), and the flat median is biased 2.7–3.1 days early for it. The spring freeze barely moves (−0.6 days per decade, 43% of counties positive). But freeze dates have a within-county standard deviation of 11–12 days, so a 17–25-year line's slope is mostly noise: the shifted quantiles fix the fall bias (+0.5 days) and still lose on pinball (−2 to −10%), and the region's slope (k = ∞) was the best k at every target, which says the county-level trend carries nothing beyond the region's. The boosted quantiles are worse still, and their conformal band reaches 0.81 coverage only by being wide. The baseline serves.

**The safe date.** With the flat quantiles, a spring freeze later than the county's q90 happened in 12.8% of county-years, above the 10% the safe date promises; the fall q10 misses 8%. The q90 of a 17–25-season record underestimates the true tail, so the app's safe planting date should be read as "about one year in eight", and the next version should use a parametric tail (or the survival challenger) rather than the empirical q90.

**First run, before the fix.** The first run of this model used the boosted quantiles without the conformal step and scored −20 to −39% with coverage 0.39–0.53; that run is kept in `models/outputs/history/epsilon_alpha/` and is what the *vs first* column of BENCHMARKS.md compares against.

**Forecasts.** 18,558 freeze-date rows and 9,273 planting rows for 2026–2028 in `models/outputs/epsilon_alpha/forecast.parquet` (model_q*, county_q*, served) and `planting.parquet` (fips, year, safe_planting_doy, first_fall_q10_doy, frost_free_days). With the baseline serving, the 2026–2028 values are the county's 2000–2025 quantiles.

## Files

- `model.py`: `history_at`, `rows_at`, `FreezeQuantiles` (conformal boosted quantiles), `shifted_quantiles`, `baseline_quantiles`.
- `run.py`: `python -m models.epsilon_frost.epsilon_alpha_freeze_dates.run [--horizons ...]`.
- `notebook.ipynb`: to be generated from `run.py` (pending).
