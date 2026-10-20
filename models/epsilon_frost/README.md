# Epsilon · Frost and planting

Freeze dates are distributions. The fall freeze is drifting later, so the distribution should move with time.

| Model | Working id | Name | Algorithm | Status |
|---|---|---|---|---|
| Epsilon Beta | F2 | Frost risk by date | The risk curve per county and calendar day: empirical, neighbor-pooled or parametric (normal) | built; the empirical curve serves (the parametric is +2.7%, under the 5% rule); gives the frost layer, the safe date and frost-free days |
| Epsilon Alpha | F1 | Freeze dates and safe planting | Trend-shifted county quantiles; challenger: conformal quantile LightGBM with year as an input; survival model pending | built; the flat county quantiles serve (both drifting variants lose 2–10%) |

The plan for each is in [`../PLAN.md`](../PLAN.md) § 4. Each model folder holds its card (`README.md`), `notebook.ipynb`, `run.py` and `model.py`.

## Re-measured statistics (national data)

From `freeze.parquet`, 3,096 counties with a spring record and 3,092 with a fall record, 26 seasons each (nClimGrid-Daily, Tmin ≤ 0 °C).

| Freeze | Median county slope, days/decade | Region median slopes | Counties with slope > 0 | Within-county sd (median) | Flat-median bias in the backtest |
|---|---|---|---|---|---|
| last spring | −0.6 (earlier) | NE −1.6 · NP −1.7 · NW −4.5 · OV +0.7 · S +0.1 · SE −2.2 · SW −2.0 · UM +0.4 · W −0.8 | 43% | 11.9 d | +1.5 d |
| first fall | +3.1 (later) | NE +3.4 · NP +4.0 · NW +4.4 · OV +3.9 · S −0.2 · SE +2.4 · SW +4.3 · UM +4.8 · W +4.5 | 81% | 10.7 d | −2.7 d |

What changed against the plan. The fall freeze is drifting later, as the spec said: +3 days per decade, in four counties out of five, and the flat median runs almost 3 days early in the backtest. But the year-to-year spread (sd 11–12 days) is four times the decade's drift, so a county's 26-year slope is noise, the region's slope is the only usable one, and even it does not pay on pinball: shifting the quantiles removes the bias and adds more variance than it removes. The flat quantiles serve for now; the plan's survival challenger, which pools the hazard across neighbors and days, is the right next attempt, and the safe date needs a parametric tail (the empirical q90 misses 13% of springs, not 10%).
