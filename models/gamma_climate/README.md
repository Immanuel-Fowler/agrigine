# Gamma · Season weather

Temperature carries a warming trend worth modeling. Rainfall has no year-to-year memory, so its honest forecast is a distribution.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Gamma Alpha | experimental | All of season weather in one model | Per-field trend-plus-climatology margins joined by a Gaussian copula | planned |
| Gamma Beta | C1 | Season temperature | Hierarchical ridge regression on year (warming trend), with a Poisson regression for day counts | planned |
| Gamma Gamma | C2 | Season rainfall distribution | Empirical quantiles of the county's own record, smoothed with neighbors when thin | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
