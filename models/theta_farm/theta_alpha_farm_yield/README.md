# Theta Alpha · Farm yield, the county as evidence

Working id: P1. Family: Theta (Your farm). Status: **built, serving** in the browser (`agrigine/lib/farmmodel.ts`, the *County as evidence* model on Predict); this folder is its Python mirror and test.

The decision behind it (2026-10-20): the county forecast is evidence, not the answer. It enters the farm's own model as an input and pulls on it as a prior; the farm's own record stays primary; the app shows "your farm" and "county forecast" as two numbers side by side.

| | |
|---|---|
| Algorithm | The farm's own model, a ridge line (λ = 1) on year, the county's yield for the season, its weeks in D2+ and its rain anomaly (the ratio to the county alone under 5 seasons), blended with the county-ratio prior: `w · own + (1 − w) · ratio · county`, `w = n/(n+k)`, k chosen per farm by the leave-one-season-out test from {1, 2, 4, 8, 16, 32}. The range is the farm's leave-one-out RMSE × 1.28, widened (never narrowed) by the county's 8-in-10 range scaled by the farm ratio. For 2026–2028 the county's yield is Alpha Beta's forecast and its rain anomaly and drought weeks the county's typical season. |
| Target | The farm's yield per acre for a season |
| Grain / horizon | Farm × crop × season; each recorded season (leave-one-out) and 2026–2028 |
| Baseline | The farm's own average (the other seasons' mean); also the hackathon's ratio model (ratio × county yield) and the farm's own trend |
| Test | Leave-one-season-out MAE per farm, averaged over the sample farms, by how many seasons the farm has |

**The sample farms.** No farm records exist in the open data, so 400 farms are made from county records: a county × crop with 12+ reported seasons, cut at a random start year (6–26 seasons), scaled by a farm ratio in 0.8–1.2, with a farm drift of ±1 bu/ac a year and 8% noise, all from a fixed seed. The county's own yields are the farm's county inputs, as in the app. This tests the formulas, not a real farm's gain.

## Result (run 2026-10-20, 6 min)

| Farms | n | MAE model | MAE farm average | Skill | MAE ratio model | vs ratio | MAE own trend | Median tested w | Serves |
|---|---|---|---|---|---|---|---|---|---|
| all | 400 | 18.10 | 36.91 | +51% | 18.09 | −0% | 32.67 | 0.37 | model |
| 3–7 seasons | 23 | 4.75 | 14.60 | +67% | 5.13 | +8% | 12.20 | 0.18 | model |
| 8–14 seasons | 197 | 18.99 | 40.15 | +53% | 19.02 | +0% | 34.98 | 0.27 | model |
| 15+ seasons | 180 | 18.83 | 36.21 | +48% | 18.73 | −1% | 32.76 | 0.42 | model |

k chosen per farm: 1 for most farms with long records, 32 for the shortest; the tested weight on the farm's own model runs from 0.18 (3–7 seasons) to 0.42 (15+ seasons), which is the design working as intended: a farm with few seasons leans on the county, a farm with many on itself.

**What the backtest said.** On these farms the model halves the error of the farm's own average and ties the plain ratio model. The tie is built into the sample: the farms were generated as a ratio to the county plus noise, so the ratio *is* the truth here and nothing can beat it; what the test shows is that letting the farm's own model in costs nothing when it has nothing to add (the weight goes low) and helps where the farm departs from the ratio (the 3–7-season farms, +8%, where the drift term matters). On real farms with their own history the own-model side is where the gain would come from, and the leave-one-out test on that farm is what decides w for it.

**What is served.** The browser model, with its score at the tested weight shown to the farmer beside the county forecast. This run's `backtest.parquet` (one row per sample farm: k, w, the MAEs, the MAE at each slider position) feeds Theta Beta's card.

## Files

- `model.py`: `county_evidence`, `leave_one_out`, `fit_county_evidence` (the TypeScript mirrored line for line), the comparison models, `sample_farms`.
- `run.py`: `python -m models.theta_farm.theta_alpha_farm_yield.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook theta_alpha`.
