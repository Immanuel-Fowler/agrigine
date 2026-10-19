# Alpha Beta · Yield trend, 1–3 seasons ahead

Working id: Y1. Family: Alpha (Crop yield). Status: **built, serving** (plain OLS trailing trend for five crops; the county expanding mean for sorghum).

| | |
|---|---|
| Algorithm | Trailing linear trend through the county's last 15 reported seasons (≥ 6), extended h years. Candidates tested: the plain OLS line, and a Huber (robust) line with its slope shrunk toward the state's median slope, w = n/(n+k), k ∈ {6, 12, 24, 48}. |
| Target | `yield_per_acre[county, crop, T+h]`, h = 1, 2, 3, six crops |
| Grain / horizon | County × crop × season; 1, 2, 3 seasons |
| Features | L block: trailing trend level and slope, reported-season count, expanding mean, state median slope |
| Baseline | County expanding mean (what the app showed before). The plain OLS trend is the second baseline. |
| Test | MAE in crop units, rolling origin 2016–2025, pooled over the ten years; separately for counties with under 10 seasons at the origin |

## Result (run 2026-10-19, 2 s, season.parquet 2026-10-19)

| Crop | h | n | MAE model | MAE expanding mean | Skill | MAE thin counties (n) | Variant | Serves |
|---|---|---|---|---|---|---|---|---|
| corn | 1 | 14,149 | 18.40 | 28.45 | +35% | 29.48 (558) | ols | model |
| corn | 2 | 14,149 | 19.64 | 29.38 | +33% | 30.13 (640) | ols | model |
| corn | 3 | 14,149 | 21.33 | 30.43 | +30% | 31.08 (726) | ols | model |
| soybeans | 1 | 12,616 | 5.50 | 8.34 | +34% | 7.75 (682) | ols | model |
| soybeans | 2 | 12,616 | 5.90 | 8.63 | +32% | 8.16 (746) | ols | model |
| soybeans | 3 | 12,616 | 6.28 | 8.93 | +30% | 8.54 (801) | ols | model |
| wheat | 1 | 7,641 | 9.51 | 10.94 | +13% | 13.11 (362) | ols | model |
| wheat | 2 | 7,641 | 10.12 | 11.14 | +9% | 13.37 (402) | ols | model |
| wheat | 3 | 7,641 | 10.55 | 11.34 | +7% | 14.68 (446) | ols | model |
| sorghum | 1 | 1,210 | 16.39 | 15.77 | -4% | 25.72 (74) | ols | baseline |
| sorghum | 2 | 1,210 | 17.93 | 16.05 | -12% | 25.90 (87) | ols | baseline |
| sorghum | 3 | 1,210 | 18.52 | 16.21 | -14% | 25.50 (103) | ols | baseline |
| cotton | 1 | 3,021 | 144.96 | 162.77 | +11% | 220.75 (177) | ols | model |
| cotton | 2 | 3,021 | 154.65 | 167.40 | +8% | 223.87 (194) | ols | model |
| cotton | 3 | 3,021 | 163.94 | 171.44 | +4% | 227.63 (213) | ols | baseline |
| rice | 1 | 532 | 444.48 | 667.26 | +33% | 1113.13 (9) | ols | model |
| rice | 2 | 532 | 480.19 | 688.14 | +30% | 1077.94 (9) | ols | model |
| rice | 3 | 532 | 501.69 | 710.34 | +29% | 929.75 (10) | ols | model |

**What the backtest said.** The plain OLS trend beats the county mean by 30–35% for corn, soybeans and rice, 13% for wheat and 11% for cotton, and loses to the mean for sorghum (−4%), where the app therefore serves the mean. Neither robustness nor shrinkage earned its place: the Huber line with state shrinkage never beat plain OLS by the required 5% on horizon 1, and it was worse on thin counties at every k, so the plain line serves. Horizon-1 MAE by candidate:

- corn: horizon-1 MAE by candidate {'ols': 18.404, 'huber_k6': 18.025, 'huber_k12': 17.969, 'huber_k24': 17.916, 'huber_k48': 17.874}
- soybeans: horizon-1 MAE by candidate {'ols': 5.497, 'huber_k6': 5.496, 'huber_k12': 5.479, 'huber_k24': 5.462, 'huber_k48': 5.449}
- wheat: horizon-1 MAE by candidate {'ols': 9.513, 'huber_k6': 9.448, 'huber_k12': 9.421, 'huber_k24': 9.396, 'huber_k48': 9.376}
- sorghum: horizon-1 MAE by candidate {'ols': 16.387, 'huber_k6': 16.485, 'huber_k12': 16.421, 'huber_k24': 16.362, 'huber_k48': 16.317}
- cotton: horizon-1 MAE by candidate {'ols': 144.963, 'huber_k6': 144.577, 'huber_k12': 144.155, 'huber_k24': 143.739, 'huber_k48': 143.415}
- rice: horizon-1 MAE by candidate {'ols': 444.483, 'huber_k6': 453.365, 'huber_k12': 451.862, 'huber_k24': 450.426, 'huber_k48': 449.413}

**Forecasts.** 20,073 forecasts for 2026–2028 across 2,381 counties. Written to `models/outputs/alpha_beta/forecast.parquet` (fips, crop, year, h, yhat) for 2026–2028; the backtest predictions are in `backtest.parquet`.

**Compared with the hackathon run** (four states, 253 counties): corn +41% and soybeans +46% there against the place average; nationally +35% and +34% on 14,149 and 12,616 county-seasons. The direction holds; the national numbers are the ones to quote.

## Files

- `model.py`: `YieldTrend` (variants `ols`, `huber`), `huber_lines` (robust lines per county and origin, cached), the two baselines, `rows_for`.
- `run.py`: `python -m models.alpha_yield.alpha_beta_yield_trend.run [--crops ...] [--k ...] [--horizons ...]`.
- `notebook.ipynb`: to be generated from `run.py` with the measurements and plots (pending).
