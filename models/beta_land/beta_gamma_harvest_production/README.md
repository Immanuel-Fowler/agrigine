# Beta Gamma · Harvest ratio and production

Working id: L2. Family: Beta (Land use). Status: **built, serving** at season end for all six crops; for seasons 1–3 ahead the county's mean ratio is served (the season's weather does not exist yet).

| | |
|---|---|
| Algorithm | Gradient-boosted trees (LightGBM, L2 loss, 15 leaves, ≥ 100 rows per leaf, learning rate 0.05, 300 trees, λ = 1) on the logit of the harvest ratio, one model per crop, counties pooled. Production is never fitted: `yield × planted acres × ratio`. |
| Target | `logit(acres_harvested / acres_planted)` for the season, clipped to [0.01, 0.99]. Harvested acres are the crop's main utilization (grain for corn, sorghum and wheat), so a corn county that chops silage has a low ratio by construction. |
| Grain / horizon | County × crop × season; season end (with the season's own weather) |
| Features | Season `mean_dsci`, `weeks_in_d2_plus`, `extreme_heat_days`, `heavy_rain_days`, `precip_anomaly_pct`; `irrigated_share`; `ratio_mean` (the county's mean ratio through the previous season); `droughty_pct` (S); climate region |
| Baseline | The county's mean harvest ratio through the previous season |
| Test | MAE on the ratio, rolling origin 2016–2025 (folds by season; the test season's weather is a feature, the previous seasons' ratios are the training answers); separately on seasons that ended under 0.8 |

## Result (run 2026-10-19, 12 s)

| Crop | n | MAE ratio model | MAE ratio county mean | Skill | Seasons under 0.8 | MAE model (under 0.8) | MAE mean (under 0.8) | Serves |
|---|---|---|---|---|---|---|---|---|
| corn | 14,371 | 0.100 | 0.149 | +33% | 3,570 | 0.222 | 0.306 | model |
| soybeans | 12,850 | 0.073 | 0.139 | +47% | 1,159 | 0.485 | 0.738 | model |
| wheat | 7,978 | 0.143 | 0.157 | +9% | 3,352 | 0.260 | 0.252 | model |
| sorghum | 1,350 | 0.122 | 0.180 | +32% | 326 | 0.306 | 0.306 | model |
| cotton | 3,049 | 0.111 | 0.166 | +33% | 639 | 0.383 | 0.446 | model |
| rice | 548 | 0.067 | 0.134 | +50% | 54 | 0.295 | 0.738 | model |

Skill by climate region (season end):

- corn: Northern Plains +48%, Ohio Valley +40%, South +37%, Southeast +30%, Upper Midwest +23%, West +17%, Southwest +10%, Northeast +8%, Northwest −21%
- soybeans: Northern Plains +60%, Upper Midwest +49%, Ohio Valley +47%, Northeast +43%, South +43%, Southeast +41%
- wheat: Southwest +28%, Northern Plains +16%, Northwest +16%, Upper Midwest +15%, South +10%, Ohio Valley +5%, Southeast +4%, West −2%, Northeast −8%
- sorghum: South +38%, Southwest +22%, Northern Plains −2%, Ohio Valley −19%
- cotton: Ohio Valley +51%, West +48%, Southeast +46%, South +24%, Southwest +13%
- rice: Ohio Valley +60%, West +53%, South +49%

**What the backtest said.** Given the season's drought and weather, the ratio is well predicted: a third to a half better than the county's mean for every crop but wheat (+9%). Wheat's ratio is driven by grazing-out and abandonment decisions in the Southern Plains that the weather features see only partly. The harder half of the job, seasons that end under 0.8 (abandonment), is where the model gains most in absolute terms (corn 0.22 vs 0.31, soybeans 0.49 vs 0.74) but is still far from right: those seasons are tail events and the model is pulled toward the county's usual ratio. The pooled model is weak where a region's counties are few (corn Northwest, sorghum Ohio Valley).

**The production range (added 2026-10-20, PLAN § 5a #4).** 2,000 draws per county and year through the three intervals: the yield as a normal in anomaly % matching Alpha Gamma's served q10/q90, the planted acres times a log residual bootstrapped from Beta Beta's backtest for the crop and horizon, the ratio moved by a logit residual bootstrapped from this model's backtest; `production_q10` and `production_q90` are the 10th and 90th percentiles of the draws. Polk County, Iowa, corn 2026: 14.7 M bu, range 9.1–17.6 M. The range is wide because the acreage interval is (planted acres change by 12% a year for corn); it is shown in the profile beside the point value.

**What is served.** At season end, the model. For 2026–2028 the served ratio is the county's mean through 2025 (the baseline), and production is `Alpha Beta yield × Beta Beta planted acres × that ratio`: 10,008 rows in `models/outputs/beta_gamma/production.parquet` (fips, crop, year, h, yhat, acres_planted, ratio_served, production). In season, once the drought and weather channels fill, the model's ratio replaces the mean; that is the Zeta/in-season step.

## Files

- `model.py`: `HarvestRatio`, `baseline_mean_ratio`, `rows_for`, `logit`/`expit`.
- `run.py`: `python -m models.beta_land.beta_gamma_harvest_production.run [--crops ...]`; reads the Alpha Beta and Beta Beta forecasts for production.
- `notebook.ipynb`: to be generated from `run.py` (pending).
