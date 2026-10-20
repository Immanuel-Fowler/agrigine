# Alpha Epsilon · Crop-loss warning

Working id: Y4. Family: Alpha (Crop yield). Status: **built; the baseline serves.** The warning beats "is the county in drought today" on every crop, but only edges the county's plain loss rate (±6%), and on the inspection date its watch list holds no more losses than the drought list (it ties for corn and cotton, trails for soybeans, wheat and sorghum). Remade on 2026-10-20 with the drought map, Delta Beta's drought chance and Alpha Delta's nowcast as inputs (PLAN § 5a): those changed nothing, which says the season cube already carried what they carry. The `loss_<crop>` channels are published and the app shows them labeled experimental.

| | |
|---|---|
| Algorithm | Gradient-boosted tree classifier (LightGBM binary: 15 leaves, ≥ 200 rows per leaf, learning rate 0.05, 300 trees, λ = 2, 80% row and 90% column subsampling), `scale_pos_weight` = (1 − p)/p for the training loss rate p, monotone constraints (+1 on heat days, hot nights, flowering heat, 30-day high departure, VPD, DSCI now, DSCI to date, D2+ weeks: more of them can only raise the chance), isotonic calibration on the season before the test season, which the model never trained on. One model per crop. |
| Target | 1 if the season's final yield ends ≤ 90% of the county's trailing trend (the OLS line known the year before, Alpha Beta's h = 1 line), on day d of the season |
| Grain / horizon | County × crop × day of season; every day of the season |
| Features | The season cube (`models/common/blocks.py`) plus, from 2026-10-20, the D2+ flag in effect, Delta Beta's 4- and 8-week drought chance and Alpha Delta's nowcast for the same day (leave-one-year-out files, so nothing from the test year leaks): fraction of the season elapsed; season-to-date rain, GDD, heat days, hot nights, flowering heat, with rain and GDD against their own normal for the day; 30-day mean high and its departure, 30-day rain departure, water balance and its departure, air dryness; soil moisture now, its departure and its season mean; DSCI now and to date; D2+ weeks to date; soil water, drought-prone share, NCCPI, climate region; the previous year's irrigated share |
| Training rows | Every 7th day of every training season × every county with a trend and a reported yield: 0.5–0.7 M rows for corn, 32 k for rice |
| Baselines | The D2+ list on the same day (1 if the county is in severe drought, else 0); for context, the training seasons' loss rate |
| Test | Brier score and AUC by quarter of the season and at season end, rolling origin 2016–2025, plus a 10-bin reliability table; the inspection-date watch list, made **year by year** (the counties with the highest predicted chance, as many as that year's D2+ list holds; pooling the ten years in one list lets a bad year crowd the others out) judged by the share of them that lost. Serves only where it beats **both** baselines by 5% on Brier and its watch list holds more losses than the drought list. |

## Result (run 2026-10-20 with the added inputs, 14 min; the first run without them scored within 0.01 Brier everywhere)

| Crop | Stage | n | Loss rate | Brier model | Brier D2+ list | Brier loss rate | Skill vs D2+ | Skill vs loss rate | AUC | AUC D2+ | Watch list: model vs drought | Serves |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| corn | third quarter | 536,142 | 20.9% | 0.1524 | 0.2065 | 0.1681 | +26% | +9% | 0.70 | 0.58 | | model |
| corn | end of season | 14,109 | 20.9% | 0.1585 | 0.2248 | 0.1681 | +29% | +6% | 0.68 | 0.59 | | model |
| corn | 8/1 watch list | 14,109 | 20.9% | 0.1551 | 0.2055 | 0.1681 | +25% | +8% | 0.69 | 0.59 | 52% vs 52% | baseline |
| soybeans | third quarter | 578,358 | 23.5% | 0.1652 | 0.2264 | 0.1811 | +27% | +9% | 0.69 | 0.58 | | model |
| soybeans | end of season | 12,573 | 23.5% | 0.1705 | 0.2479 | 0.1811 | +31% | +6% | 0.69 | 0.59 | | model |
| soybeans | 8/1 watch list | 12,573 | 23.5% | 0.1761 | 0.2325 | 0.1811 | +24% | +3% | 0.64 | 0.57 | 48% vs 51% | baseline |
| wheat | end of season | 7,618 | 24.7% | 0.1790 | 0.2506 | 0.1885 | +29% | +5% | 0.65 | 0.57 | | model |
| wheat | 5/1 watch list | 7,618 | 24.7% | 0.1810 | 0.2431 | 0.1885 | +26% | +4% | 0.64 | 0.58 | 47% vs 52% | baseline |
| sorghum | end of season | 1,210 | 37.7% | 0.2417 | 0.3645 | 0.2360 | +34% | −2% | 0.59 | 0.58 | | baseline |
| sorghum | 8/1 watch list | 1,210 | 37.7% | 0.2368 | 0.3256 | 0.2360 | +27% | −0% | 0.61 | 0.60 | 62% vs 64% | baseline |
| cotton | end of season | 3,007 | 30.6% | 0.2272 | 0.3854 | 0.2124 | +41% | −7% | 0.56 | 0.51 | | baseline |
| cotton | 8/1 watch list | 3,007 | 30.6% | 0.2253 | 0.3302 | 0.2124 | +32% | −6% | 0.53 | 0.53 | 42% vs 40% | baseline |
| rice | end of season | 532 | 10.3% | 0.0983 | 0.2462 | 0.0934 | +60% | −5% | 0.55 | 0.48 | | baseline |
| rice | 8/1 watch list | 532 | 10.3% | 0.1030 | 0.1936 | 0.0934 | +47% | −10% | 0.53 | 0.47 | 10% vs 5% | baseline |

The first and second quarters of every season sit at or below the loss rate (AUC 0.49–0.62); the full table is in `scores.json` and BENCHMARKS.md.

**What the backtest said.** Two baselines, two stories. Against the D2+ list the warning looks strong (+25–60% on Brier), but a 0/1 list is a poor probability and that comparison flatters any calibrated model. Against the county's own loss rate, the honest yardstick, the warning gains 6–9% for corn and soybeans from mid-season on (AUC 0.68–0.70 at harvest, up from 0.54–0.56 in the first quarter as the weather accumulates), 5% for wheat at the very end, and nothing for sorghum, cotton and rice, whose losses are not written in the season's weather at the county scale (AUC 0.53–0.59). The watch-list test, which is what a warning is for, is a tie at best: year by year, the counties in D2+ on August 1 hold as many eventual losses (52% for corn, 51% for soybeans) as the same number of counties ranked by the model (52%, 48%); the model wins in 5 of 10 years for corn and 3 of 10 for wheat. Drought is the loss signal, and the model's other inputs (heat, water balance, soil, the drought chance, the nowcast) rank losses no better than the drought map does by itself on that date. The first version of this test pooled the ten years into one list, which let the worst year crowd out the others and read as the model losing by 5–12 points; the year-by-year test is the right one and is what the card scores.

The loss rates themselves (21–38% of county-seasons under 90% of trend; 10% for rice) are higher than the ~12% the plan assumed, because the trailing trend is a noisy expectation: a county's season falls 10% under its extrapolated line far more often than under its long-run mean.

**What is served.** `daily_loss_<crop>.npy`: the calibrated chance for every county on every day 2000–2025 (each season from a model that never saw it or its calibration season; the loss rate before the season, the final value after it), published as the `loss_<crop>` channels. The card's serving decision is the baseline, so the app shows the chance with its test score beside it and treats it as experimental; 2026–2028 have no value (the season's weather does not exist yet).

**Compared with the hackathon run** (four states): there the August 1 inspection list caught 36% of corn losses against the drought list's 33%; nationally it is 52% vs 52%. The four-state gain did not survive the country.

## Files

- `model.py`: `LossWarning` (fit with calibration, `predict_raw`, `predict`); the rows come from `models/alpha_yield/alpha_delta_yield_nowcast/model.py` (`SeasonRows`).
- `run.py`: `python -m models.alpha_yield.alpha_epsilon_loss_warning.run [--crops ...] [--no-loyo]`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook alpha_epsilon`.
