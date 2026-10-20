# Alpha · Crop yield

Yield is a trend plus weather. The trend is predictable years out; the weather part only becomes predictable once the season is under way.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Alpha Alpha | experimental | All of crop yield in one model | Multi-task neural network: a sequence encoder over daily weather plus a learned county embedding, with one output head per task | planned |
| Alpha Beta | Y1 | Yield trend, 1–3 seasons ahead | Plain OLS trailing trend (Huber + state shrinkage tested, did not win) | **serving** (mean for sorghum) |
| Alpha Gamma | Y2 | Yield range | Quantile LightGBM + conformal calibration; the county's own quantiles win most pairs | **built** (serves corn, cotton h=1; county quantiles elsewhere) |
| Alpha Delta | Y3 | In-season yield nowcast | Gradient-boosted trees (Huber, monotone) on the season to date | built; serves for wheat at harvest (+6%) and sorghum from mid-season (+6–8%); the trend serves for corn, soybeans, cotton and rice |
| Alpha Epsilon | Y4 | Crop-loss warning | Calibrated gradient-boosted classifier | built; the baseline serves (beats the D2+ list on Brier, not the loss rate; its watch list holds fewer losses than the drought list) |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

The spec's justifying numbers, measured again on every county (reported seasons only; the detrended residual is the surprise against the trailing trend known the year before):

| crop     |   counties |   under_10_seasons |   lag1_detrended |   trend_r2_median |   slope_per_decade_median | unit   |   n_seasons |
|:---------|-----------:|-------------------:|-----------------:|------------------:|--------------------------:|:-------|------------:|
| corn     |       2321 |                445 |            0.025 |             0.369 |                      21.3 | bu/ac  |       24413 |
| soybeans |       1923 |                338 |            0.089 |             0.369 |                       6.3 | bu/ac  |       21724 |
| wheat    |       2104 |                671 |            0.055 |             0.189 |                       6.1 | bu/ac  |       14274 |
| sorghum  |        802 |                467 |            0.171 |             0.077 |                       5.6 | bu/ac  |        2353 |
| cotton   |        580 |                197 |            0.028 |             0.266 |                     119.6 | lb/ac  |        5007 |
| rice     |        112 |                 27 |            0.104 |             0.543 |                     563.8 | lb/ac  |         994 |

What they say: once the trend is out, next season is essentially uncorrelated with this one for every crop (lag-1 ≤ 0.17; sorghum highest), so the years-ahead forecast is the trend and nothing more. The trend explains a third of within-county variance for corn, soybeans and rice and much less for sorghum (0.08), which is why the trend loses to the mean there. Thin counties (under 10 seasons) are a fifth of corn counties and over half of sorghum's, which is where any shrinkage would have to earn its keep; so far it has not.
