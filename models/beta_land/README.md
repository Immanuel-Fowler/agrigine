# Beta · Land use

What gets planted, harvested and irrigated. Strongly persistent, so last year is the baseline to beat.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Beta Alpha | experimental | All of land use in one model | Chained gradient-boosted trees: planted acres first, then harvest ratio and irrigated share conditioned on it | planned |
| Beta Beta | L1 | Planted acres | Ridge regression on log changes in acres; a gradient-boosted challenger replaces it only if it wins | built; serves at h=1 for corn, soybeans, sorghum and h=2–3 for rice, last value elsewhere |
| Beta Gamma | L2 | Harvest ratio and production | Gradient-boosted trees on the logit of the harvest ratio; production is plain multiplication | built; serves at season end, +9% to +50% over the county mean |
| Beta Delta | L3 | Irrigated share | Last value plus the state's drift, or a ridge line; the last value serves | built; the last value serves (the share is thinly reported and noisy; candidates lose 1–42%) |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

Measured on `land_use()` for all counties with planted acres, 2000–2025 (`models/outputs/beta_stats.md` is this table).

| Crop | Counties | Lag-1 autocorrelation of log acres (median county) | Lag-1 autocorrelation of the changes | Median absolute yearly change (log) | Harvest ratio mean | Harvest ratio p10 | Seasons under 0.8 | Irrigated share mean |
|---|---|---|---|---|---|---|---|---|
| corn | 2,324 | 0.51 | −0.40 | 0.087 | 0.796 | 0.350 | 29.0% | 0.32 |
| soybeans | 1,923 | 0.55 | −0.39 | 0.078 | 0.904 | 0.818 | 9.5% | 0.27 |
| wheat | 2,107 | 0.45 | −0.29 | 0.181 | 0.740 | 0.217 | 38.7% | 0.24 |
| sorghum | 802 | 0.50 | −0.30 | 0.260 | 0.771 | 0.266 | 32.3% | 0.26 |
| cotton | 580 | 0.56 | −0.17 | 0.168 | 0.855 | 0.424 | 18.4% | 0.41 |
| rice | 112 | 0.35 | −0.38 | 0.134 | 0.918 | 0.900 | 8.1% | 0.67 |

What changed against the plan. "Strongly persistent" was the four-state picture; nationally, a county's log acres carry only about half of last year into this year, and the *changes* are negatively autocorrelated (rotation: a jump up tends to be followed by a step back). That is exactly the signal a regression on the last two changes can use, and it is worth 6–8% at one season (Beta Beta) and nothing further out, except for rice. The harvest ratio is far from a constant: corn's p10 is 0.35 (silage counties, grain is the counted utilization), wheat's 0.22 (grazing-out, abandonment), so the ratio model (Beta Gamma) has real variance to explain and the season's weather explains a third to a half of it.
