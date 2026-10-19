# Beta · Land use

What gets planted, harvested and irrigated. Strongly persistent, so last year is the baseline to beat.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Beta Alpha | experimental | All of land use in one model | Chained gradient-boosted trees: planted acres first, then harvest ratio and irrigated share conditioned on it | planned |
| Beta Beta | L1 | Planted acres | Ridge regression on log changes in acres; a gradient-boosted challenger replaces it only if it wins | planned |
| Beta Gamma | L2 | Harvest ratio and production | Gradient-boosted trees on the logit of the harvest ratio; production is plain multiplication | planned |
| Beta Delta | L3 | Irrigated share | Last value plus the state's average drift | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
