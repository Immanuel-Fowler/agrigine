# Delta · Drought and water

Drought has real memory over weeks to months. This is where short-horizon models earn the most.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Delta Alpha | experimental | All of drought and water in one model | Temporal convolutional network over the last 180 days, with one output head per drought target | planned |
| Delta Beta | D1 | Severe drought in 4 and 8 weeks | Gradient-boosted tree classifier with calibrated probabilities | built; serves both horizons: +79% / +66% vs the usual rate, onset AUC 0.93 / 0.87 |
| Delta Gamma | D2 | Drought intensity path | Gradient-boosted tree regressors, one per horizon bucket, fading to the normal beyond 26 weeks | built; persistence serves (the model loses to "no change" out to 12 weeks, +7% at 13–26 but only +4.7% over the fade); 2026–2028 maps = last map, then the fade |
| Delta Delta | D3 | Soil moisture and water balance | The measured fade or an AR(2) on departures from the calendar-day normal, against the normal alone | built; the fade serves: +67% soil, +28% water balance, +27% 30-day rain in the first month, nothing past 90 days; the AR(2) never beat the fade |
| Delta Epsilon | D4 | Season drought summary | LightGBM: Poisson for weeks, L2 for DSCI, stacked binaries for the worst level, from the year's end | built, serving for 2026: weeks +22%, DSCI +15%, level +9%, P(D2+) +16% over the typical season |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

From the weekly Drought Monitor maps for all 3,109 counties, 2000–2025 (`models/common/blocks.py`: `drought_daily`, `drought_labels`).

| Statistic | Value |
|---|---|
| Share of county-days in severe drought (D2+ on > 1% of the county) | 15.0% (2000: 21%, 2005: 10%, 2010: 5%, 2015: 10%, 2020: 10%, 2025: 15%) |
| Chance a county not in D2+ today is in D2+ within 4 weeks (an onset) | 3.9% |
| Chance a county is in D2+ at any point in the next 4 / 8 weeks (all days) | 16.7% / 20.0% |
| DSCI weekly autocorrelation at 1 / 4 / 8 / 13 / 26 / 52 weeks | 0.97 / 0.87 / 0.74 / 0.62 / 0.43 / 0.26 |
| Fade of the drought-chance departure from the usual rate (half-life) | 94–96 days; still 0.05 at 400 days |

What changed against the plan. Nothing in the design: drought's memory is as long nationally as it was in the four states (lag-4 autocorrelation 0.87), which is why persistence is a strong baseline and why a classifier that sees the current map plus the 30-day water state beats it by a quarter rather than by a lot. The family thesis holds: this is where short-horizon models earn the most (Delta Beta: +79% vs the usual rate at four weeks, 0.93 AUC on onsets), and Delta Gamma (the DSCI path) and Delta Delta (soil moisture) have the same memory to work with.
