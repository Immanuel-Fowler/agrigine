# Zeta · Risk and loss

Insurance and storm money is zero-heavy and concentrated in a few years. Models predict occurrence and rank risk instead of promising dollar accuracy.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Zeta Alpha | experimental | All of risk and loss in one model | Multi-task gradient-boosted trees with Tweedie loss across every cause and storm type | planned |
| Zeta Beta | R1 | Insurance loss risk by cause | Two-stage gradient boosting: a classifier for any payout, then a Gamma-loss regressor for the amount | built; serves for drought (+8%), hail (+5%), freeze (+10%), price (+23%); the 10-year mean for heat, wet, wind, other |
| Zeta Gamma | R2 | Storm frequency | Poisson rate model with shrinkage toward the regional rate and a reporting trend | built; the county's own mean serves (every k > 0 and the trend are worse) |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

Crop-insurance indemnities (RMA cause of loss) over every county × crop × year with planted acres, 2000–2025, by cause group; storm reports from NOAA Storm Events.

| Cause group | County-crop-years with any payout | Share of all dollars | Dollars in the top 1% of county-crop-years | Dollars in the worst year |
|---|---|---|---|---|
| drought | 61.7% | 34.1% | 41% | 22% (2012) |
| heat | 31.3% | 5.7% | 61% | 17% (2022) |
| wet | 70.0% | 22.6% | 35% | 12% (2019) |
| hail | 23.6% | 5.1% | 59% | 9% (2014) |
| wind | 18.3% | 2.4% | 71% | 15% (2020) |
| freeze | 18.1% | 1.8% | 69% | 15% (2007) |
| price | 40.4% | 5.1% | 56% | 23% (2008) |
| other | 43.2% | 7.1% | 55% | 14% (2022) |

Memory: a county-crop paid for drought last year is paid again 79% of the time against 35% when it was not (wet: 85% vs 40%; price: 62% vs 28%). Storm reports: 12.2 per county-year on average, with the between-county spread of county means (sd 8.8) larger than the within-county year-to-year spread (sd 7.1), so a county's own rate is most of the storm-frequency story.

What changed against the plan. "Zero-heavy" is true for the small causes (hail, wind, freeze paid in under a quarter of county-crop-years, with 59–71% of their dollars in the top 1% of rows) but not for drought and wet, which pay in 62–70% of county-crop-years nationally and spread their dollars more evenly (35–41% in the top 1%). The two-stage design still fits both: the classifier matters for the rare causes, the amount model for the common ones. Payout history carries a lot (the 79%/35% drought memory), which is why the 10-year mean is a strong baseline and the test is per-acre MAE and dollar ranking rather than dollar accuracy.
