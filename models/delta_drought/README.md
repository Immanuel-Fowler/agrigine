# Delta · Drought and water

Drought has real memory over weeks to months. This is where short-horizon models earn the most.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Delta Alpha | experimental | All of drought and water in one model | Temporal convolutional network over the last 180 days, with one output head per drought target | planned |
| Delta Beta | D1 | Severe drought in 4 and 8 weeks | Gradient-boosted tree classifier with calibrated probabilities | planned |
| Delta Gamma | D2 | Drought intensity path | Gradient-boosted tree regressors, one per horizon bucket, fading to the normal beyond 26 weeks | planned |
| Delta Delta | D3 | Soil moisture and water balance | AR(2) on departures from the calendar-day normal | planned |
| Delta Epsilon | D4 | Season drought summary | Gradient-boosted trees: Poisson loss for weeks, an ordinal classifier for severity | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
