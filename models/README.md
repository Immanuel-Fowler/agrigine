# models

Every predictive model in Agrigine: eight families named by Greek letters, each with an experimental Alpha model and its specialists, and Pantheon, the agent that runs them. The full plan is [PLAN.md](PLAN.md).

| Family | Covers | Folder |
|---|---|---|
| Alpha | Crop yield | `alpha_yield/` |
| Beta | Land use | `beta_land/` |
| Gamma | Season weather | `gamma_climate/` |
| Delta | Drought and water | `delta_drought/` |
| Epsilon | Frost and planting | `epsilon_frost/` |
| Zeta | Risk and loss | `zeta_risk/` |
| Eta | Satellite | `eta_satellite/` |
| Theta | Your farm | `theta_farm/` |
| — | Pantheon, the agent | `pantheon/` |

Shared code is in `common/`; outputs go to `outputs/` (gitignored, published as a release). The three hackathon notebooks in `../notebooks/` are the four-state predecessors and stay for reference until each family's first model replaces them.

## Running (once `common/` exists)

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r models/requirements.txt
python -m models.alpha_yield.alpha_beta_yield_trend.run      # one model: backtest, fit, outputs, card
python -m models.run_all --step 1                             # a build step from PLAN.md § 5
python -m models.common.registry --benchmarks > BENCHMARKS.md # regenerate the benchmarks from the cards
```
