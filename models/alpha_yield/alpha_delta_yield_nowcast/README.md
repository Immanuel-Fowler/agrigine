# Alpha Delta · In-season yield nowcast

Working id: Y3. Family: Alpha (Crop yield). Status: **built; serves for wheat at season end and sorghum from mid-season; the trend serves everywhere else.** The `yield_<crop>` channels are published for every crop, labeled experimental where the trend serves.

| | |
|---|---|
| Algorithm | Gradient-boosted trees (LightGBM, Huber loss with δ = 10 points: robust like L1, which LightGBM cannot combine with monotone constraints; 15 leaves, ≥ 200 rows per leaf, learning rate 0.05, 300 trees, λ = 2, 80% row and 90% column subsampling) with monotone constraints: heat days, hot nights, flowering heat, the 30-day high departure, VPD, DSCI now, DSCI to date and D2+ weeks can only lower the prediction. One model per crop, trained on every 7th day of every earlier season. Fitted on the raw anomaly: the plan's centering (fit on the anomaly minus the training mean, so an ordinary season predicts the trend) was tested first and shifted every prediction 6–16 points low nationally, because the training seasons run above their trailing trends on average; without it corn goes from −3% to +1%, wheat from 0% to +6%, sorghum from +2% to +6%. |
| Target | (final yield ÷ trailing trend − 1) × 100 on day d of the season; the trend is the OLS line known the year before (Alpha Beta's h = 1 line) |
| Grain / horizon | County × crop × day of season; every day of the season to its end |
| Features | The season cube (`models/common/blocks.py`): fraction of the season elapsed; season-to-date rain, GDD, heat days, hot nights, flowering heat, with rain and GDD against their own normal for the day; 30-day mean high and its departure, 30-day rain departure, water balance and its departure, air dryness; soil moisture now, its departure and its season mean; DSCI now and to date; D2+ weeks to date; soil water, drought-prone share, NCCPI, climate region; the previous year's irrigated share |
| Training rows | 0.5–0.7 M for corn, soybeans and wheat; 46 k sorghum; 150 k cotton; 24 k rice |
| Baseline | The trend alone (a 0% anomaly) |
| Test | MAE in percentage points by quarter of the season and at season end, rolling origin 2016–2025; the inspection-date watch list, made year by year (the counties with the lowest predicted anomaly, as many as that year's D2+ list holds; August 1, May 1 for wheat) judged by the share of them that lost at least 10% |

## Result (run 2026-10-20, 13 min)

| Crop | Stage | n | MAE nowcast | MAE trend | Skill | Bias | Watch list: model vs drought | Serves |
|---|---|---|---|---|---|---|---|---|
| corn | third quarter | 536,142 | 14.44 | 14.93 | +3% | −1.15 | | baseline |
| corn | end of season | 14,109 | 14.72 | 14.93 | +1% | −2.35 | | baseline |
| corn | 8/1 watch list | 14,109 | 14.38 | 14.93 | +4% | | 53% vs 52% (1,313 listed, 2,945 losses) | baseline |
| soybeans | last quarter | 578,358 | 12.45 | 12.83 | +3% | +1.62 | | baseline |
| soybeans | end of season | 12,573 | 12.68 | 12.83 | +1% | +0.97 | | baseline |
| soybeans | 8/1 watch list | 12,573 | 12.98 | 12.83 | −1% | | 49% vs 51% (1,109 listed, 2,950 losses) | baseline |
| wheat | last quarter | 578,968 | 17.38 | 18.25 | +5% | −3.10 | | baseline |
| wheat | end of season | 7,618 | 17.14 | 18.25 | +6% | −2.90 | | model |
| wheat | 5/1 watch list | 7,618 | 17.43 | 18.25 | +4% | | 46% vs 52% (781 listed, 1,885 losses) | baseline |
| sorghum | third quarter | 45,980 | 26.53 | 28.71 | +8% | −5.30 | | model |
| sorghum | last quarter | 47,190 | 26.67 | 28.71 | +7% | −8.54 | | model |
| sorghum | end of season | 1,210 | 26.94 | 28.71 | +6% | −11.46 | | model |
| sorghum | 8/1 watch list | 1,210 | 27.37 | 28.71 | +5% | | 64% vs 64% (220 listed, 456 losses) | baseline |
| cotton | end of season | 3,007 | 17.57 | 17.39 | −1% | −2.07 | | baseline |
| cotton | 8/1 watch list | 3,007 | 18.35 | 17.39 | −5% | | 40% vs 40% (372 listed, 919 losses) | baseline |
| rice | end of season | 532 | 6.48 | 6.01 | −8% | +0.96 | | baseline |
| rice | 8/1 watch list | 532 | 6.69 | 6.01 | −11% | | 14% vs 5% (54 listed, 55 losses) | baseline |

The first two quarters sit at or below the trend for every crop (−1 to −11%); the full table by quarter is in `scores.json` and BENCHMARKS.md.

**What the backtest said.** Nationally the season's weather, water and drought explain little of a county's final yield beyond its trend. The skill curve rises through the season for every crop except rice and cotton, but at harvest only wheat (+6%) and sorghum (+6%; +8% in the third quarter) clear 5%; corn and soybeans end at +1%, the four-state hackathon's +11% for soybeans did not survive the country. The August 1 watch list, scored year by year, says the same thing from the other side: the model's lowest-ranked counties hold no more eventual losses than the counties simply in D2+ that day (53% vs 52% for corn, 49% vs 51% for soybeans, 64% vs 64% for sorghum). Sorghum's gain comes with a −11-point bias at the end: its anomalies are large and the Huber loss shrinks toward the middle. Rice (irrigated, 112 counties) is unpredictable from weather and the nowcast only adds noise.

Why so little: all counties share one year's weather, so 26 seasons are about 20 independent examples per region, and irrigation (a third of corn acres, two thirds of rice) decouples yield from rain. The hypothesis in the plan, that irrigated share would rescue corn, did not hold: it is in the features and corn still ties the trend. The honest use of this model is the direction of a season from mid-summer (the third-quarter skill is +3% corn, +8% sorghum), not a number.

**What is served.** `daily_yield_<crop>.npy`: the nowcast for every county on every day 2000–2025 (each season from a model that never saw it; the trend, 0%, before the season; the final nowcast after it), published as the `yield_<crop>` channels and read by the *Expected yield this season* layer and the county profile, which show the test score beside the value. The card's serving decision is the trend for corn, soybeans, cotton and rice, so the app calls their nowcast experimental. 2026–2028 have no value (the season's weather does not exist yet); the season forecast (Alpha Beta) carries those years.

## Files

- `model.py`: `SeasonRows` (the per-crop feature rows from the season cube, shared with Alpha Epsilon), `season_table`, `YieldNowcast`.
- `run.py`: `python -m models.alpha_yield.alpha_delta_yield_nowcast.run [--crops ...] [--no-loyo] [--center]`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook alpha_delta`.
