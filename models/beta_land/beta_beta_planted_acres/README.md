# Beta Beta · Planted acres

Working id: L1. Family: Beta (Land use). Status: **built, serving where it wins** (ridge at horizon 1 for corn, soybeans and sorghum, and at horizons 2–3 for rice; the last reported value everywhere else).

| | |
|---|---|
| Algorithm | Ridge regression (α = 1, features median-filled) on the change in log planted acres. A LightGBM challenger (L1 loss, 15 leaves, ≥ 100 rows per leaf, learning rate 0.05, 300 trees, λ = 1, 80% row subsampling) replaces it only where it wins by 5%. |
| Target | `log(acres_planted[T+h] / acres_planted[T])`, h = 1, 2, 3, six crops. Log changes are scale-free, so a 500-acre county and a 200,000-acre county train the same model. |
| Grain / horizon | County × crop × season; 1, 2, 3 seasons |
| Features | `dlog1`, `dlog2` (the last two log changes), `crop_mix` (this crop's share of the county's planted acres), `state_dlog1` (the state's log change), `anom_t0` (yield anomaly at the origin), `harvest_ratio`, `irrigated_share`, `dsci_t0` (season mean DSCI), `log_acres`, climate region, horizon |
| Baseline | The last reported value (no change). |
| Test | MAE in log acres (a relative error), rolling origin 2016–2025, pooled; also the mean absolute percentage error and the MAE in acres |

## Result (run 2026-10-19, 52 s)

| Crop | h | n | MAE log acres model | MAE log acres last value | Skill | MAPE model | MAPE last | MAE acres model | MAE acres last | Ridge | LightGBM | Serves |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| corn | 1 | 11,872 | 0.122 | 0.132 | +8% | 12.4% | 13.2% | 4,433 | 4,769 | 0.122 | 0.124 | model (ridge) |
| corn | 2 | 11,826 | 0.127 | 0.130 | +2% | 13.4% | 12.9% | 4,701 | 4,530 | 0.127 | 0.129 | baseline (ridge) |
| corn | 3 | 11,782 | 0.154 | 0.153 | -1% | 16.5% | 15.4% | 6,084 | 5,602 | 0.154 | 0.154 | baseline (ridge) |
| soybeans | 1 | 10,749 | 0.101 | 0.109 | +7% | 10.6% | 11.2% | 4,647 | 5,072 | 0.101 | 0.103 | model (ridge) |
| soybeans | 2 | 10,762 | 0.118 | 0.118 | +0% | 12.7% | 12.3% | 5,390 | 5,419 | 0.118 | 0.119 | baseline (ridge) |
| soybeans | 3 | 10,737 | 0.134 | 0.136 | +1% | 14.8% | 14.2% | 6,074 | 6,025 | 0.134 | 0.137 | baseline (ridge) |
| wheat | 1 | 5,550 | 0.211 | 0.212 | +0% | 22.8% | 22.6% | 4,176 | 3,726 | 0.211 | 0.210 | baseline (ridge) |
| wheat | 2 | 5,939 | 0.257 | 0.244 | -5% | 30.7% | 28.6% | 5,115 | 4,631 | 0.257 | 0.260 | baseline (ridge) |
| wheat | 3 | 5,904 | 0.307 | 0.295 | -4% | 38.0% | 36.1% | 6,021 | 5,569 | 0.307 | 0.313 | baseline (ridge) |
| sorghum | 1 | 743 | 0.283 | 0.300 | +6% | 32.5% | 39.0% | 7,112 | 6,966 | 0.283 | 0.284 | model (ridge) |
| sorghum | 2 | 749 | 0.354 | 0.341 | -4% | 41.2% | 47.3% | 9,103 | 7,781 | 0.354 | 0.352 | baseline (ridge) |
| sorghum | 3 | 756 | 0.387 | 0.387 | -0% | 44.4% | 52.2% | 8,781 | 8,754 | 0.422 | 0.387 | baseline (lgbm) |
| cotton | 1 | 2,635 | 0.220 | 0.221 | +0% | 22.9% | 23.3% | 6,373 | 5,787 | 0.220 | 0.222 | baseline (ridge) |
| cotton | 2 | 2,589 | 0.273 | 0.272 | -0% | 27.3% | 28.5% | 8,033 | 7,072 | 0.273 | 0.282 | baseline (ridge) |
| cotton | 3 | 2,556 | 0.313 | 0.308 | -2% | 31.2% | 33.0% | 9,489 | 8,096 | 0.313 | 0.334 | baseline (ridge) |
| rice | 1 | 434 | 0.204 | 0.211 | +3% | 21.8% | 22.7% | 8,045 | 8,158 | 0.204 | 0.200 | baseline (ridge) |
| rice | 2 | 433 | 0.204 | 0.220 | +7% | 21.8% | 24.3% | 7,343 | 7,715 | 0.204 | 0.230 | model (ridge) |
| rice | 3 | 427 | 0.209 | 0.270 | +22% | 21.2% | 28.6% | 7,255 | 9,564 | 0.209 | 0.228 | model (ridge) |

**What the backtest said.** Planted acres are close to a random walk with mean reversion: the median county's log acres have a lag-1 autocorrelation of only 0.45–0.56 (counties move a lot year to year), and the lag-1 autocorrelation of the *changes* is −0.17 to −0.40, which is the rotation signal the ridge model picks up. It is worth 6–8% at one season for corn, soybeans and sorghum and nothing beyond, where mean reversion has already played out and the last value is as good as anything. Rice is the exception (+22% at three seasons): few counties, strongly rotating acreage, so the regression's pull toward the county's own level beats persistence more the further out it goes. Wheat and cotton gain nothing at any horizon. LightGBM never beat ridge by 5%; the one place it was chosen (sorghum h=3, 8% better than ridge) it still only ties the baseline, so the baseline serves.

The acres-MAE column is usually *worse* for the model where the log MAE is better: the log loss weights every county equally, the acres loss is dominated by the largest ones, where "no change" is a very good guess. The app shows the model only where the decision column says so.

**Forecasts.** 10,086 acreage forecasts for 2026–2028 across 1,644 counties (those with 2025 planted acres), written to `models/outputs/beta_beta/forecast.parquet` (fips, crop, year, h, acres_last, acres_model, served). Beta Gamma multiplies them into production.

## Files

- `model.py`: `PlantedAcres` (variants `ridge`, `lgbm`), `baseline_last`, `rows_for`.
- `run.py`: `python -m models.beta_land.beta_beta_planted_acres.run [--crops ...] [--horizons ...]`.
- `notebook.ipynb`: to be generated from `run.py` (pending).
