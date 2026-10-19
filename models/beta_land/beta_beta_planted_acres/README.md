# Beta Beta · Planted acres

Working id: L1. Family: Beta (Land use). Status: **planned**.

| | |
|---|---|
| Algorithm | Ridge regression on log changes in acres; a gradient-boosted challenger replaces it only if it wins |
| Target | see PLAN.md § 4 |
| Grain / horizon | see PLAN.md § 4 |
| Features | the shared blocks named in PLAN.md § 4 |
| Baseline | see PLAN.md § 4 |
| Test | rolling origin 2016–2025; see PLAN.md § 4 |

## Scores

None yet. `run.py` writes `models/outputs/beta_beta/scores.json`; this section is regenerated from it.

## Files

- `notebook.ipynb`: measurements, the backtest, the final fit, with the reasoning written down.
- `run.py`: the same as a script, for the release build.
- `model.py`: `fit`, `predict`, `predict_interval`.
