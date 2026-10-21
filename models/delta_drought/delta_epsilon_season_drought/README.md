# Delta Epsilon · Season drought summary, one season out

Working id: D4. Family: Delta (Drought and water). Status: **built, serving** all three summaries for 2026: weeks in D2+ (+22% over the county's typical season), mean DSCI (+15%) and the worst level (+9%), and the chance of severe drought next season (+16% Brier, AUC 0.73). The 2026 drought fields of the predicted seasons come from this model; 2027–2028 stay the typical season (one season out only).

| | |
|---|---|
| Algorithm | LightGBM (15 leaves, ≥ 100 rows per leaf, learning rate 0.05, 300 trees, λ = 1, 80% row and 90% column subsampling): Poisson for weeks in D2+, L2 for the mean DSCI, and five stacked binaries P(level ≥ j) made monotone for the worst level, with expected level = Σ P(≥ j) and P(D2+) = P(≥ 3). One pooled model across crop windows, crop as a feature |
| Target | Next season's weeks in D2+, mean DSCI and worst Drought Monitor level for the county and crop window |
| Grain / horizon | County × crop × season; one season ahead |
| Features | At the year's end: the ending season's weeks, mean DSCI and worst level; the county's typical season through it (expanding means); the DSCI on the last map of the year; Dec 31 soil moisture and the county's Dec 31 mean; soil water, drought-prone share; crop; climate region |
| Baseline | The county's typical season through the origin (expanding mean weeks and DSCI, expected level); for P(D2+) the pooled base rate |
| Test | MAE per target and Brier/AUC for P(D2+), rolling origin 2016–2025, 78,420 county-crop-seasons |

## Result (run 2026-10-20, 69 s)

| Target | n | MAE model | MAE typical season | Skill | Serves |
|---|---|---|---|---|---|
| weeks in D2+ | 78,420 | 3.78 | 4.86 | +22% | model |
| mean DSCI | 78,420 | 53.1 | 62.8 | +15% | model |
| worst level (expected, 0–5) | 78,420 | 0.93 | 1.02 | +9% | model |
| P(D2+) next season | 78,420 | Brier 0.191 | base rate 0.226 | +16% (AUC 0.73) | model |

Skill on weeks by climate region: Northwest +41%, West +33%, Northern Plains +31%, Southwest +30%, South +23%, Southeast +21%, Upper Midwest +11%, Northeast +5%, Ohio Valley +2%.

**What the backtest said.** The drought a county ends the year in carries into the next season: the DSCI on the last map of December and the Dec 31 soil moisture are what the model reads, and they are worth a fifth of the typical season's error on weeks in D2+. The gain is in the West and the Plains, where droughts last across winters (+30–41%), and small in the humid East (+2–5%), where a dry year rarely says anything about the next. This is the same memory Delta Beta uses at 4–8 weeks and Delta Gamma found at 13–26 weeks, read once at the year's end for the whole coming season.

**What is served.** `forecast.parquet` (county × crop for 2026: the modeled weeks, mean DSCI and worst level with the typical values and the chance of D2+); `outputs.py` writes the served values into the predicted 2026 season's drought fields (weeks in D2+, mean DSCI, worst level), so the *Weeks in severe drought*, *Drought intensity* and *Worst drought level* layers for 2026 show the outlook from the end of 2025 rather than the county's average.

## Files

- `model.py`: `table`, `SeasonDrought`.
- `run.py`: `python -m models.delta_drought.delta_epsilon_season_drought.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook delta_epsilon`.
