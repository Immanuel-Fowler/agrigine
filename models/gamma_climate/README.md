# Gamma · Season weather

Temperature carries a warming trend worth modeling. Rainfall has no year-to-year memory, so its honest forecast is a distribution.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Gamma Alpha | experimental | All of season weather in one model | Per-field trend-plus-climatology margins joined by a Gaussian copula | planned |
| Gamma Beta | C1 | Season temperature | Linear warming trend per county with the slope shrunk toward the climate region's; Poisson trend for day counts | built; serves for temperature, GDD and hot nights (+6% to +23%), flat mean for heat days |
| Gamma Gamma | C2 | Season rainfall distribution | Empirical quantiles of the county's own record, smoothed with neighbors when thin | built; the county's own quantiles serve, the LightGBM challenger loses 7–27% |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

Per county and crop window, a line through 2000–2025; the median county's slope per decade, the climate regions' median slopes, the lag-1 autocorrelation of the detrended residuals (median county), and the share of counties with a positive slope.

| Crop window | Counties | tavg °C/decade | tavg by region | GDD/decade | Rain mm/decade | Rain slope > 0 | Lag-1 detrended: tavg | gdd | rain |
|---|---|---|---|---|---|---|---|---|---|
| corn | 2,321 | +0.29 | NE 0.37 · NP 0.25 · NW 0.51 · OV 0.28 · S 0.26 · SE 0.24 · SW 0.24 · UM 0.37 · W 0.38 | +35 | +4 | 57% | −0.06 | −0.12 | −0.01 |
| soybeans | 1,923 | +0.33 | NE 0.42 · NP 0.27 · OV 0.33 · S 0.28 · SE 0.28 · UM 0.41 | +48 | +1 | 52% | −0.12 | −0.13 | +0.04 |
| wheat | 2,104 | +0.42 | NE 0.48 · NP 0.23 · NW 0.24 · OV 0.44 · S 0.42 · SE 0.54 · SW 0.26 · UM 0.38 · W 0.36 | +92 | +7 | 61% | +0.06 | +0.06 | −0.08 |
| sorghum | 802 | +0.33 | NE 0.43 · NP 0.26 · OV 0.31 · S 0.39 · SE 0.29 · SW 0.37 · W 0.54 | +44 | −7 | 33% | +0.02 | +0.05 | +0.03 |
| cotton | 580 | +0.29 | OV 0.18 · S 0.33 · SE 0.26 · SW 0.30 · W 0.44 | +41 | +19 | 74% | +0.05 | +0.06 | +0.02 |
| rice | 112 | +0.18 | OV 0.11 · S 0.17 · W 0.51 | +33 | +54 | 86% | +0.18 | +0.14 | −0.02 |

What changed against the plan. Both theses hold nationally. Temperature: 98–100% of counties warm over the window, by 0.2–0.5 °C per decade, so a flat 26-year mean is biased cold by a third to half a degree for 2026–2028 and the trend is worth serving (Gamma Beta). The slope is a regional quantity: the region's median beats the county's own line almost everywhere. Rainfall: the detrended lag-1 autocorrelation is within ±0.1 of zero for every window, so last season says nothing about next season and the distribution is the forecast (Gamma Gamma); rainfall slopes are small, mixed in sign (33–86% of counties positive) and not worth a trend. Hot nights warm like the mean; extreme heat days do not trend cleanly and keep the flat mean.
