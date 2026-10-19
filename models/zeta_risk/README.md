# Zeta · Risk and loss

Insurance and storm money is zero-heavy and concentrated in a few years. Models predict occurrence and rank risk instead of promising dollar accuracy.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Zeta Alpha | experimental | All of risk and loss in one model | Multi-task gradient-boosted trees with Tweedie loss across every cause and storm type | planned |
| Zeta Beta | R1 | Insurance loss risk by cause | Two-stage gradient boosting: a classifier for any payout, then a Gamma-loss regressor for the amount | planned |
| Zeta Gamma | R2 | Storm frequency | Poisson rate model with shrinkage toward the regional rate | planned |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

To be filled when the family is started: the numbers the spec cites for the four-state data, measured again on all 3,109 counties, and whether each design still holds.
