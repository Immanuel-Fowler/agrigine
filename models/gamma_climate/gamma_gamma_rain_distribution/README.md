# Gamma Gamma · Season rainfall distribution

Working id: C2. Family: Gamma (Season weather). Status: **built, serving** the county's empirical p10/p50/p90 (neighbor-pooled while the record is thin). The app shows season rain for 2026–2028 as a range labeled *typical*, replacing the hard-coded 0% anomaly.

| | |
|---|---|
| Algorithm | Empirical p10/p50/p90 of the county's own season rainfall through the origin. A county with under 20 seasons pools the seasons of its 4 nearest counties (by lat/lon) before taking quantiles. A LightGBM quantile challenger (α = 0.1, 0.5, 0.9; 15 leaves, ≥ 200 rows per leaf, learning rate 0.05, 300 trees, λ = 1; conformally widened on the latest known year) is backtested so its skill is on the record. |
| Target | p10, p50, p90 of season `precip_mm` for each crop window at T+h, h = 1, 2, 3 |
| Grain / horizon | County × crop window × season; 1, 2, 3 seasons (the distribution is the same at every horizon) |
| Features | The county's rainfall record through the origin; its 4 nearest counties when thin. Challenger: lat, lon, climate region, trailing mean and sd, last 1 and 3 seasons, year |
| Baseline | The county's own empirical quantiles, no pooling |
| Test | Mean pinball loss over the three quantiles, rolling origin 2016–2025; coverage of the p10–p90 band (target 0.80); MAE of the median |

## Result (run 2026-10-19, 137 s)

| Crop window | h | n | Pinball pooled | Pinball own | Skill | Thin share | Pinball LightGBM | Skill LightGBM | Coverage pooled / own / LightGBM | Median MAE pooled / own / LightGBM | Serves |
|---|---|---|---|---|---|---|---|---|---|---|---|
| corn | 1 | 23,210 | 31.0 | 31.0 | +0% | 40% | 37.9 | -22% | 0.76 / 0.75 / 0.76 | 97 / 97 / 122 | baseline |
| corn | 2 | 23,210 | 31.0 | 31.1 | +0% | 50% | 34.9 | -12% | 0.76 / 0.74 / 0.78 | 97 / 97 / 110 | baseline |
| corn | 3 | 23,210 | 31.0 | 31.1 | +0% | 60% | 36.5 | -17% | 0.77 / 0.74 / 0.79 | 97 / 97 / 117 | baseline |
| soybeans | 1 | 19,230 | 36.9 | 37.0 | +0% | 40% | 43.5 | -17% | 0.74 / 0.72 / 0.74 | 116 / 116 / 141 | baseline |
| soybeans | 2 | 19,230 | 37.1 | 37.3 | +0% | 50% | 43.1 | -15% | 0.74 / 0.72 / 0.74 | 117 / 117 / 139 | baseline |
| soybeans | 3 | 19,230 | 37.3 | 37.5 | +0% | 60% | 45.8 | -22% | 0.74 / 0.71 / 0.73 | 118 / 118 / 149 | baseline |
| wheat | 1 | 21,040 | 42.6 | 42.5 | -0% | 50% | 53.6 | -26% | 0.74 / 0.72 / 0.75 | 132 / 131 / 171 | baseline |
| wheat | 2 | 21,040 | 43.0 | 42.9 | -0% | 60% | 54.4 | -27% | 0.74 / 0.72 / 0.72 | 133 / 132 / 174 | baseline |
| wheat | 3 | 21,040 | 43.1 | 43.0 | -0% | 70% | 53.4 | -24% | 0.74 / 0.71 / 0.74 | 134 / 133 / 166 | baseline |
| sorghum | 1 | 8,020 | 29.2 | 29.2 | +0% | 40% | 34.1 | -17% | 0.77 / 0.75 / 0.73 | 93 / 93 / 109 | baseline |
| sorghum | 2 | 8,020 | 29.3 | 29.4 | +0% | 50% | 36.0 | -22% | 0.77 / 0.75 / 0.71 | 94 / 94 / 113 | baseline |
| sorghum | 3 | 8,020 | 29.5 | 29.5 | +0% | 60% | 36.6 | -24% | 0.77 / 0.75 / 0.73 | 95 / 94 / 117 | baseline |
| cotton | 1 | 5,800 | 39.9 | 40.0 | +0% | 40% | 48.3 | -21% | 0.76 / 0.74 / 0.77 | 127 / 126 / 156 | baseline |
| cotton | 2 | 5,800 | 40.0 | 40.3 | +1% | 50% | 47.8 | -19% | 0.76 / 0.73 / 0.78 | 127 / 127 / 149 | baseline |
| cotton | 3 | 5,800 | 40.2 | 40.5 | +1% | 60% | 49.4 | -22% | 0.76 / 0.73 / 0.75 | 128 / 127 / 161 | baseline |
| rice | 1 | 1,120 | 46.9 | 47.2 | +1% | 40% | 50.3 | -7% | 0.74 / 0.72 / 0.74 | 147 / 146 / 158 | baseline |
| rice | 2 | 1,120 | 47.7 | 48.0 | +1% | 50% | 53.5 | -12% | 0.74 / 0.72 / 0.72 | 150 / 149 / 155 | baseline |
| rice | 3 | 1,120 | 48.5 | 48.9 | +1% | 60% | 59.7 | -22% | 0.74 / 0.72 / 0.71 | 151 / 150 / 171 | baseline |

**What the backtest said.** Rain has no year-to-year memory at the county scale: the detrended lag-1 autocorrelation of season rainfall is −0.08 to +0.04 for every crop window (family README). So the honest forecast is the climatological distribution, and the test confirms it: the neighbor-pooled quantiles tie the county's own (+0–1%), with slightly better coverage (0.74–0.77 vs 0.71–0.75) because pooling widens the thin early folds; the LightGBM challenger, which sees the last seasons and the year, is 7–27% worse on pinball and 20–35 mm worse on the median even after conformal widening brings its coverage to 0.71–0.79. The "serves: baseline" decision means the county's own quantiles; the pooled and own versions are the same number once a county has 20 seasons, which every county does from 2020 on, so the forecast file's `p10_mm/p50_mm/p90_mm` are the county's own quantiles of 2000–2025.

The band's realized coverage is 0.74–0.77 against a target of 0.80: the p10/p90 of 17–25 seasons are themselves inside the distribution's tails. That is the limit of a 26-year record, not something a model fixes.

**Forecasts.** 24,165 county × crop × year rows in `models/outputs/gamma_gamma/forecast.parquet` (p10_mm, p50_mm, p90_mm, own_*, n_seasons, served).

## Files

- `model.py`: `neighbors`, `quantiles_through`, `challenger_rows`, `RainQuantiles` (the conformal boosted challenger).
- `run.py`: `python -m models.gamma_climate.gamma_gamma_rain_distribution.run [--crops ...] [--horizons ...]`.
- `notebook.ipynb`: to be generated from `run.py` (pending).
