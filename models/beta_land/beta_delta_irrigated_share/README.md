# Beta Delta · Irrigated share

Working id: L3. Family: Beta (Land use). Status: **built; the last value serves** (every crop and horizon but sorghum one season out, which rests on 29 rows). The 2026–2028 irrigated share in the app stays the last reported value.

| | |
|---|---|
| Algorithm | Two candidates against persistence: the last share plus the state's last change carried h years (*drift*), and a ridge line (λ = 1) on the county's last two shares, the state's change, the drought-prone share and the soil water (*ridge*); the ridge serves only where it beats the drift by 5%, and either only where it beats the last value by 5% |
| Target | `irrigated_share[county, crop, T+h]`, h = 1, 2, 3 (harvested irrigated acres ÷ harvested acres, from the NASS practice breakdown) |
| Grain / horizon | County × crop × season; 1, 2, 3 seasons |
| Baseline | The last reported share |
| Test | MAE on the share, rolling origin 2016–2025 |

## Result (run 2026-10-20, 1 s)

| Crop | h | n | MAE model | MAE last value | Skill | Drift | Ridge | Serves |
|---|---|---|---|---|---|---|---|---|
| corn | 1 | 217 | 0.183 | 0.167 | −10% | 0.193 | 0.183 | last value |
| corn | 2 | 183 | 0.153 | 0.109 | −41% | 0.178 | 0.153 | last value |
| corn | 3 | 191 | 0.172 | 0.121 | −42% | 0.219 | 0.172 | last value |
| soybeans | 1 | 133 | 0.230 | 0.236 | +2% | 0.270 | 0.230 | last value |
| soybeans | 2 | 108 | 0.174 | 0.137 | −27% | 0.174 | 0.176 | last value |
| soybeans | 3 | 115 | 0.192 | 0.167 | −15% | 0.265 | 0.192 | last value |
| wheat | 1 | 79 | 0.171 | 0.169 | −1% | 0.171 | 0.183 | last value |
| wheat | 2 | 92 | 0.192 | 0.181 | −6% | 0.219 | 0.192 | last value |
| wheat | 3 | 101 | 0.198 | 0.178 | −11% | 0.198 | 0.208 | last value |
| sorghum | 1 | 29 | 0.268 | 0.315 | +15% | 0.318 | 0.268 | model (ridge; 29 rows) |
| sorghum | 2 | 35 | 0.211 | 0.210 | −1% | 0.211 | 0.231 | last value |
| sorghum | 3 | 30 | 0.244 | 0.220 | −11% | 0.244 | 0.249 | last value |
| cotton | 1 | 98 | 0.194 | 0.186 | −4% | 0.194 | 0.187 | last value |
| cotton | 2 | 79 | 0.192 | 0.175 | −9% | 0.235 | 0.192 | last value |
| cotton | 3 | 77 | 0.220 | 0.177 | −24% | 0.238 | 0.220 | last value |

Rice has no practice breakdown in NASS (it is all irrigated) and is not scored.

**What the backtest said.** The irrigated share is reported for few county-years (NASS publishes the practice split only where both practices are large enough: 79–217 test rows per crop over ten years), and where it is reported it is noisy: the same county's share moves 0.11–0.24 between reports, so last year's value is already the best guess and both candidates add error, badly so at longer horizons (−24 to −42%). Sorghum's +15% at one season rests on 29 rows and is kept only because the rule says so; it changes almost nothing in the app. The honest answer is the one the plan expected: the share is a slow, thinly reported quantity, and persistence serves.

**What is served.** `forecast.parquet` (share_last, share_model, served); `outputs.py` writes the served share into the predicted seasons' irrigation field, which is the last value everywhere but sorghum 2026.

## Files

- `model.py`: `rows_for`, `IrrigatedShare` (variants drift, ridge), `baseline_last`.
- `run.py`: `python -m models.beta_land.beta_delta_irrigated_share.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook beta_delta`.
