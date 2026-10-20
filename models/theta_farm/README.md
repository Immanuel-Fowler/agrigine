# Theta · Your farm

Models fitted in the browser to one farm's own records, anchored to the county models above.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Theta Beta | P2 | Farm yield with a trust slider | Theta Alpha with the county-forecast weight exposed to the farmer; default = the tested weight | built; the tested weight is best in every group, 100% on the farm is 14–71% worse |
| Theta Alpha | P1 | Farm yield, the county as evidence | The farm's own model with the county forecast as an input, blended with the county-ratio prior at a tested weight; in the browser | built; +51% vs the farm average on 400 sample farms, ties the ratio model (the sample is a ratio), +8% on 3–7-season farms |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

There are no farm records in the open data, so the statistics are of the sample farms (400, made from county records, `theta_alpha_farm_yield/model.py: sample_farms`): 6–26 seasons each (median 13), farm ratio 0.8–1.2 to the county, 8% noise. On them the farm's own average misses by 37 crop units on average, the farm's own trend by 33, the ratio to the county by 18, and the county-as-evidence model by 18, with the tested weight on the farm's own model rising from 0.18 at 3–7 seasons to 0.42 at 15+. What a real farm adds beyond its ratio to the county is exactly what these samples cannot show; the per-farm leave-one-out test in the browser is what measures it for each farmer.
