# Theta Beta · Farm yield with a trust slider

Working id: P2. Family: Theta (Your farm). Status: **built, serving** in the browser (the *County as evidence, your trust* model on Predict).

The same model as Theta Alpha with the weight on the farm's own model set by the farmer: a slider from "trust the county forecast" (0%) to "trust my records" (100%), whose default is Theta Alpha's tested weight. The score the app shows is always the leave-one-season-out score at the tested weight; the score at the farmer's setting is shown beside it, labeled as theirs, so the slider cannot manufacture a better number.

| | |
|---|---|
| Algorithm | Theta Alpha's blend with w from the slider |
| Baseline | The farm's own average |
| Test | Leave-one-season-out MAE at the tested weight and at 0, 25, 50, 75 and 100% on the farm, averaged over Theta Alpha's 400 sample farms |

## Result (from Theta Alpha's run, 2026-10-20)

| Farms | Tested weight (MAE) | 0% on the farm | 25% | 50% | 75% | 100% |
|---|---|---|---|---|---|---|
| all | 18.10 | 18.09 (+0%) | 18.36 (−1%) | 19.47 (−8%) | 20.95 (−16%) | 22.78 (−26%) |
| 3–7 seasons | 4.75 | 5.13 (−8%) | 5.33 (−12%) | 6.02 (−27%) | 6.96 (−47%) | 8.13 (−71%) |
| 8–14 seasons | 18.99 | 19.02 (−0%) | 19.35 (−2%) | 21.01 (−11%) | 23.14 (−22%) | 25.69 (−35%) |
| 15+ seasons | 18.83 | 18.73 (+1%) | 18.95 (−1%) | 19.50 (−4%) | 20.34 (−8%) | 21.46 (−14%) |

(In parentheses: the change against the tested weight; negative is worse.)

**What the backtest said.** On the sample farms the tested weight is the best or within 1% of it in every group, and sliding toward "trust my records" costs accuracy steadily: 26% worse at 100% over all farms, 71% worse for farms with 3–7 seasons, whose own three to seven points cannot carry a model. That is the case for keeping the default where the test puts it and for showing the farmer what their setting costs. Sliding toward the county costs nothing here because these farms are built from the county; on a real farm with its own history the loss would run the other way, and the farm's own leave-one-out test would show it.

## Files

- `run.py`: `python -m models.theta_farm.theta_beta_trust_slider.run` (reads Theta Alpha's backtest).
- The browser code is `fitCountyEvidence` in `agrigine/lib/farmmodel.ts` with the `slider` option; the slider is in `components/predict/FarmPredict.tsx`.
