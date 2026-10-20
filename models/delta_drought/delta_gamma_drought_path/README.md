# Delta Gamma · Drought intensity path

Working id: D2. Family: Delta (Drought and water). Status: **built; persistence serves.** The weekly Drought Monitor maps for 2026–2028 exist now (PLAN § 5a #2): the last recorded map carried forward for the modeled horizons, then the measured fade to each county's week-of-year normal. The learned path did not earn its place: it is worse than "no change" out to 12 weeks and only 4.7% better than the fade at 13–26 weeks, under the 5% rule.

| | |
|---|---|
| Algorithm | Gradient-boosted trees (LightGBM, L2: 31 leaves, ≥ 200 rows per leaf, learning rate 0.05, 300 trees, λ = 1, 80% row and 90% column subsampling) on the change in DSCI k weeks ahead, one model per horizon bucket (1–4, 5–12, 13–26 weeks) with k as a feature; beyond 26 weeks the measured fade (departure × r[k], r the pooled lag autocorrelation of the weekly departures, monotone, 0 under 0.05) to the week-of-year normal. The map level comes from the DSCI by the level most often seen at each 10-point DSCI bin in the record. |
| Target | DSCI[w+k] − DSCI[w] per county, k = 1..26 weeks |
| Grain / horizon | County × map week; 1–26 weeks modeled, then the fade |
| Features | DSCI now and 4, 8, 12 weeks ago; D0–D4 shares now; the 30-day water balance, 30-day rain and soil-moisture departures on the map date; week of year (sine, cosine); the county's normal DSCI now and the gap to its normal at the target week; k |
| Training rows | Every 2nd map week whose target lands before the test year, at k ∈ {1,2,3,4}, {5,7,9,11,12}, {13,16,19,22,26}: 5–7 M rows per fold |
| Baselines | The better of persistence (no change) and the county's week-of-year normal, per bucket; the fade is the third candidate |
| Test | MAE in DSCI points by horizon bucket, rolling origin 2016–2025, pooled over every map week of the test year and every county (6.5–21.9 M county-week-horizons per bucket) |

## Result (run 2026-10-20; the recorded 13,900 s include the laptop asleep)

| Horizon | n | MAE model | MAE fade | MAE persistence | MAE normal | Skill vs persistence | Fade vs persistence | Model vs fade | Serves |
|---|---|---|---|---|---|---|---|---|---|
| 1–4 weeks | 6,460,502 | 26.2 | 25.7 | 22.5 | 82.2 | −16% | −14% | −2% | persistence |
| 5–12 weeks | 12,771,772 | 53.8 | 56.0 | 52.9 | 82.3 | −2% | −6% | +4% | persistence |
| 13–26 weeks | 21,871,815 | 71.4 | 74.9 | 76.5 | 82.8 | +7% | +2% | +5% | persistence (the model's +4.7% over the fade is under the 5% rule) |

**What the backtest said.** The weekly map's memory is so strong (lag-4 autocorrelation 0.87, lag-13 0.62) that "the map stays as it is" is a hard baseline: it beats the normal by 73% at four weeks and still by 8% at half a year. The learned change, fitted by least squares, is right on average and wrong county by county: DSCI moves in jumps (a map re-drawn a category at a time), so a model that predicts the expected change spreads error onto the many weeks where nothing moved, and loses 16% to persistence in the first month. At 13–26 weeks the mean reversion it learns starts to pay (+7% over persistence) but only edges the simple fade (+4.7%), and the rule holds. An L1 objective would likely close the short-lead gap (it would predict the median change, zero), and is the next thing to try; it is not in this run.

**What is served.** For 2026–2028: weeks 1–26 after Dec 30, 2025 carry the last recorded map (persistence); from week 27 the departure fades to the county's week-of-year normal (fade half-life 30 weeks, measured). `future_dsci.npy` and `future_level.npy` ([week][county], 157 maps), written by `build_app.py --with-predictions` into `drought/2026–2028.bin` beside the recorded years, with the state drought shares extended for the index.

## Files

- `model.py`: `weekly`, `week_normal`, `daily_departures`, `rows`, `DroughtPath`, `weekly_fade_curve`, `level_from_dsci`.
- `run.py`: `python -m models.delta_drought.delta_gamma_drought_path.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook delta_gamma`.
