# Zeta Gamma · Storm frequency

Working id: R2. Family: Zeta (Risk and loss). Status: **built; the county's own mean serves.** Neither shrinking a county's storm rate toward its region's nor a national reporting trend beats the county's own mean reports per season, so the 2026–2028 storm counts in the app stay the county's 2000–2025 average by type, as before, now with a tested reason.

| | |
|---|---|
| Algorithm | A Poisson rate per county and crop window: the county's mean damaging reports (hail, wind, tornado, flood) through the origin, shrunk toward its climate region's rate with w = n/(n+k), k ∈ {0, 2, 5, 10, 20, 50}, with or without a national reporting-trend factor (a line through the national yearly count); the best by MAE serves if it beats the county mean by 5% |
| Target | Damaging storm reports in the county's crop window next season |
| Grain / horizon | County × crop × season; one season ahead (carried to 2027–2028) |
| Baseline | The county's own mean through the origin (what the app shows) |
| Test | MAE in reports per season, rolling origin 2016–2025, 186,540 county-crop-seasons (8.2 reports per season on average) |

## Result (run 2026-10-20, 21 s)

| Variant | MAE |
|---|---|
| county mean (baseline, k = 0) | 4.711 |
| k = 2 | 4.747 |
| k = 5 | 4.829 |
| k = 10 | 4.979 |
| k = 20 | 5.232 |
| k = 50 | 5.658 |
| county mean + reporting trend | 4.839 |
| k = 5 + trend | 4.951 |

Skill of the best variant over the baseline: +0% (it is the baseline).

**What the backtest said.** A county's storm reports are its own: the between-county spread of county means (sd 8.8 reports) is larger than any county's year-to-year spread (sd 7.1), so borrowing the region's rate only blurs a county toward neighbors that are not like it, and every k > 0 is worse. The reporting trend does not help either: NOAA's report counts have grown nationally, but the growth is uneven across counties and years, and a national factor adds more error than it removes. Twenty-six seasons of a county's own counts are the forecast. Damage dollars are not modeled, by design: the top 1% of county-years hold most of them (family README), and the app shows the county average with that caveat.

**What is served.** `forecast.parquet` (the county's rate and mean for 2026–2028, split by type with the county's own mix); the app keeps the mean, which `build_app.py` already fills for predicted seasons.

## Files

- `model.py`: `season_counts` (reports per county × crop window × year, by type), `rate_forecast`.
- `run.py`: `python -m models.zeta_risk.zeta_gamma_storm_frequency.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook zeta_gamma`.
