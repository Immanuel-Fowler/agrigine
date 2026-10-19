# Alpha Beta · Yield trend, 1–3 seasons ahead

Working id: Y1. Family: Alpha (Crop yield). Status: **planned**.

| | |
|---|---|
| Algorithm | Robust linear regression (Huber) on year, with empirical-Bayes shrinkage of each county's slope toward its state |
| Target | see PLAN.md § 4 |
| Grain / horizon | see PLAN.md § 4 |
| Features | the shared blocks named in PLAN.md § 4 |
| Baseline | see PLAN.md § 4 |
| Test | rolling origin 2016–2025; see PLAN.md § 4 |

## Scores

None yet. `run.py` writes `models/outputs/alpha_beta/scores.json`; this section is regenerated from it.

## Files

- `notebook.ipynb`: measurements, the backtest, the final fit, with the reasoning written down.
- `run.py`: the same as a script, for the release build.
- `model.py`: `fit`, `predict`, `predict_interval`.
