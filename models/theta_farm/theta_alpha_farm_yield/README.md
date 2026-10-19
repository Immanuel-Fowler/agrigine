# Theta Alpha · Farm yield

Working id: P1. Family: Theta (Your farm). Status: **planned**.

| | |
|---|---|
| Algorithm | Shrunk ratio to the county forecast (empirical Bayes), in the browser; challenger: a hierarchical Bayesian model fitted by variational inference |
| Target | see PLAN.md § 4 |
| Grain / horizon | see PLAN.md § 4 |
| Features | the shared blocks named in PLAN.md § 4 |
| Baseline | see PLAN.md § 4 |
| Test | rolling origin 2016–2025; see PLAN.md § 4 |

## Scores

None yet. `run.py` writes `models/outputs/theta_alpha/scores.json`; this section is regenerated from it.

## Files

- `notebook.ipynb`: measurements, the backtest, the final fit, with the reasoning written down.
- `run.py`: the same as a script, for the release build.
- `model.py`: `fit`, `predict`, `predict_interval`.
