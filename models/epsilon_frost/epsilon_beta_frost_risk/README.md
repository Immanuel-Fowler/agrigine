# Epsilon Beta · Frost risk by date

Working id: F2. Family: Epsilon (Frost and planting). Status: **built; the empirical curve serves.** This is the model that restores the app's *Frost risk for this date* layer, the safe planting date and the frost-free days as one consistent curve per county (PLAN § 5a #1). The parametric curve beats the empirical one by 2.7% (spring) and 2.6% (fall) on Brier, under the 5% rule, so the empirical curve is what the app shows.

| | |
|---|---|
| Algorithm | Three curves per county and calendar day, from the years ≤ the origin. **Empirical** (baseline): the share of years whose last spring freeze fell on or after the day (fall: whose first freeze had come by the day); a year with no freeze counts as no risk. **Pooled**: the same share over the county's and its 8 nearest counties' years. **Normal**: the county's freeze-date mean and sd, each shrunk toward its neighbors' with w = n/(n+8), and the risk as the normal survival function, capped by the share of years with any freeze. |
| Target | Spring: P(another freeze on or after day d), days 1–220. Fall: P(a freeze has come by day d), days 200–366. The safe planting date is the first spring day at ≤ 10%; the frost-free end the last fall day at ≤ 10%; the freeze-date quantiles are the curve's crossings. |
| Grain / horizon | County × calendar day; a static channel (Epsilon Alpha found no usable drift, so the curve does not move with the year) |
| Baseline | The empirical curve |
| Test | Brier of the daily risk against what happened, every day of every test year 2016–2025, pooled over 3,096 (spring) / 3,092 (fall) counties; the safe-date miss share (a freeze after the spring safe date, before the fall frost-free end; target ≤ 10%); mean pinball of the implied q10/q50/q90 dates |

## Result (run 2026-10-20, 9 s)

| Half-year | Curve | Brier | Skill vs empirical | Safe-date miss | Pinball, q10/50/90 (days) | Serves |
|---|---|---|---|---|---|---|
| spring | empirical | 0.0352 | — | 9.5% | 3.45 | yes |
| spring | pooled | 0.0362 | −2.9% | 8.0% | 3.53 | |
| spring | normal | 0.0342 | +2.7% | 9.0% | 3.34 | |
| fall | empirical | 0.0414 | — | 5.7% | 3.07 | yes |
| fall | pooled | 0.0420 | −1.5% | 5.1% | 3.07 | |
| fall | normal | 0.0403 | +2.6% | 6.7% | 2.97 | |

**What the backtest said.** The empirical curve is hard to beat: a county's 16–25 past freeze dates already describe its risk by date to within a Brier of 0.035–0.041, and the two ways of smoothing it move that by under 3%. Pooling neighbors makes the curve slightly *worse* (−1.5 to −2.9%): neighbors differ in elevation and exposure more than the record is noisy. The parametric curve is the better smoother (+2.7%, and its implied quantiles beat Epsilon Alpha's flat quantiles, 3.34 vs 3.41 days of pinball for spring), but not by enough to replace the record. The safe planting date from the empirical curve misses in 9.5% of springs, inside the 10% promise; Epsilon Alpha's spring q90 missed 12.8% because it treated springs with no freeze as missing rather than as no risk, which this curve handles.

**What is served.** `risk_spring.npy` and `risk_fall.npy` ([county][366 calendar slots], %), published as the `frost_spring` and `frost_fall` static channels in `predict/static.bin` and read by the *Frost risk for this date* layer and the county profile for any date, including 2026–2028; `planting.parquet` (safe planting day, frost-free end, frost-free days) feeds the predicted years' safe planting date and frost-free days in the season files.

## Files

- `model.py`: `table`, `curves` (the three candidates), `truth`, `safe_date`, `quantile_from_curve`.
- `run.py`: `python -m models.epsilon_frost.epsilon_beta_frost_risk.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook epsilon_beta`.
