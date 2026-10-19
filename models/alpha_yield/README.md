# Alpha · Crop yield

Yield is a trend plus weather. The trend is predictable years out; the weather part only becomes predictable once the season is under way.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Alpha Alpha | experimental | All of crop yield in one model | Multi-task neural network: a sequence encoder over daily weather plus a learned county embedding, with one output head per task | planned |
| Alpha Beta | Y1 | Yield trend, 1–3 seasons ahead | Robust linear regression (Huber) on year, with empirical-Bayes shrinkage of each county's slope toward its state | planned |
| Alpha Gamma | Y2 | Yield range | Quantile gradient-boosted trees (q10, q90) | planned |
| Alpha Delta | Y3 | In-season yield nowcast | Gradient-boosted trees with absolute-error loss and monotone constraints | planned |
| Alpha Epsilon | Y4 | Crop-loss warning | Gradient-boosted tree classifier with isotonic probability calibration | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
