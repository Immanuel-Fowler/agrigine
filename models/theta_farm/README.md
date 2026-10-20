# Theta · Your farm

Models fitted in the browser to one farm's own records, anchored to the county models above.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Theta Beta | P2 | Farm yield with a trust slider | Theta Alpha with the county-forecast weight exposed to the farmer; default = the tested weight | planned |
| Theta Alpha | P1 | Farm yield | Shrunk ratio to the county forecast (empirical Bayes), in the browser; challenger: a hierarchical Bayesian model fitted by variational inference | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
