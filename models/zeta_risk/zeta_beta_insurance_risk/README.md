# Zeta Beta · Insurance loss risk by cause

Working id: R1. Family: Zeta (Risk and loss). Status: **built; serves for drought, hail, freeze and price; the 10-year mean serves for heat, wet, wind and other.** The 2026–2028 insurance-payout fields in the app come from the model where it serves and from the county's 10-year mean elsewhere.

| | |
|---|---|
| Algorithm | Two-stage gradient-boosted trees per cause group (LightGBM): a binary classifier for any payout next season (31 leaves, ≥ 100 rows per leaf, learning rate 0.05, 300 trees, λ = 1, 80% row and 90% column subsampling) and a Gamma regressor for the dollars per planted acre where there was one (15 leaves, same otherwise); expected loss = p × amount |
| Target | Next season's indemnity per planted acre for the county, crop and cause group (drought, heat, wet, hail, wind, freeze, price, other), and the chance of any |
| Grain / horizon | County × crop × cause × season; one season ahead (2026; carried to 2027–2028, since the inputs a year out are the same climatology) |
| Features | The cause's 10-year mean $/acre and share of years paid through the origin, last year's $/acre and policies indemnified; log planted acres, irrigated share; soil water, drought-prone share, NCCPI; the county's typical season through the origin (mean DSCI, D2+ weeks, heat days); yield volatility (L block); crop; climate region |
| Baseline | The cause's 10-year mean payout per planted acre (what the app showed) |
| Test | Per-acre MAE of the expected payout against the actual, zeros included; AUC of the any-payout chance against ranking by the 10-year mean; the share of all dollars in the top decile of predicted risk; rolling origin 2016–2025, 31,983 county-crop-seasons per cause |

## Result (run 2026-10-20, 2.5 min)

| Cause | Paid | AUC model | AUC history | MAE model ($/ac) | MAE 10-yr mean | Skill | Top-decile dollars: model / mean | Serves |
|---|---|---|---|---|---|---|---|---|
| drought | 68% | 0.821 | 0.733 | 11.73 | 12.78 | +8% | 30% / 32% | model |
| heat | 40% | 0.801 | 0.736 | 2.63 | 2.74 | +4% | 64% / 65% | mean |
| wet | 82% | 0.849 | 0.730 | 13.47 | 12.39 | −9% | 29% / 30% | mean |
| hail | 24% | 0.900 | 0.858 | 1.13 | 1.20 | +5% | 79% / 77% | model |
| wind | 25% | 0.822 | 0.767 | 1.89 | 1.88 | −0% | 58% / 59% | mean |
| freeze | 16% | 0.807 | 0.767 | 0.58 | 0.64 | +10% | 49% / 52% | model |
| price | 51% | 0.753 | 0.675 | 1.17 | 1.52 | +23% | 30% / 33% | model (a market effect; in the total only) |
| other | 57% | 0.779 | 0.634 | 5.65 | 5.53 | −2% | 52% / 45% | mean |

**What the backtest said.** The classifier is the half that works: whether a county-crop will be paid for a cause next season is ranked 5–15 AUC points better than its payout history ranks it, for every cause. The dollars are the hard half: the amount in a paid year is dominated by the year (2012 for drought, 2019 for wet), which no feature at the origin knows, so the expected payout beats the 10-year mean by 5–10% where the chance moves a lot between counties (drought, hail, freeze) and loses where payouts are nearly universal and the amount is all that varies (wet, 82% paid; other). The top-decile test says the same from the dollar side: the model's riskiest tenth holds the same share of dollars as the mean's riskiest tenth, within two points, except for "other" where the model ranks better but misses on size. Price decline is the model's best cause (+23%) because its payouts follow the policy structure (which counties and crops carry revenue protection) more than the weather, and that structure is in the history; it is a market effect, kept out of the per-cause layers and shown in the total only.

**What is served.** `forecast.parquet` (county × crop × cause × year: the chance of any payout, the expected $/acre and USD, the 10-year mean, and which serves); `outputs.py` writes the served USD per cause into the predicted seasons' insurance fields, so the *Insurance payouts*, *per acre*, *drought payouts* and *main cause of loss* layers show 2026–2028 from the model for drought, hail, freeze and price and from the mean for the rest.

## Files

- `model.py`: `payouts`, `table` (the rows with the history and typical-season features), `LossRisk` (fit, predict).
- `run.py`: `python -m models.zeta_risk.zeta_beta_insurance_risk.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook zeta_beta`.
