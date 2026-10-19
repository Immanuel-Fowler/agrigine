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

Shared code is in `common/`: `data.py` (loaders), `blocks.py` (feature blocks), `backtest.py` (the rolling-origin harness), `metrics.py`, `trend.py` (vectorized OLS, Poisson and shrinkage), `registry.py` (cards, history, BENCHMARKS.md) and `outputs.py` (the app writers). Outputs go to `outputs/`: the forecasts and backtests are gitignored (published as a release), the cards, scores and run history are tracked so every run can be compared. The hackathon notebooks in `../notebooks/` were the four-state predecessors; their scores are kept in `../notebooks/BENCHMARKS_hackathon.md` and are not used.

## Running

From the repo root, with the pipeline's `data/national/` in place:

```bash
source notebooks/.venv/bin/activate && pip install -r models/requirements.txt
python -m models.alpha_yield.alpha_beta_yield_trend.run        # one model: backtest, final fit, forecasts, card
python -m models.alpha_yield.alpha_gamma_yield_range.run       # step 1, the annual engine, in order:
python -m models.beta_land.beta_beta_planted_acres.run         #   Alpha Beta, Alpha Gamma, Beta Beta, Beta Gamma,
python -m models.beta_land.beta_gamma_harvest_production.run   #   Gamma Beta, Gamma Gamma, Epsilon Alpha
python -m models.gamma_climate.gamma_beta_season_temperature.run
python -m models.gamma_climate.gamma_gamma_rain_distribution.run
python -m models.epsilon_frost.epsilon_alpha_freeze_dates.run
python -m models.common.registry                               # outputs/registry.json with the serving table
python -m models.common.registry --benchmarks > BENCHMARKS.md  # the benchmarks, with every earlier run compared
python3 pipeline/build_app.py --with-predictions               # the app files with 2026–2028 (models/common/outputs.py)
cd agrigine && npm run deploy
```

To watch what is running, in another terminal: `python3 models/status.py` (a live panel: running jobs, the MODIS pull, each model log's last lines and folds, which cards exist). Log a run so the panel sees it: `python -m models.<family>.<model>.run 2>&1 | tee models/outputs/logs/<model>.log`.

Each `run.py` takes `--crops` and `--horizons` to run a subset. A run appends to `outputs/history/<model>/`, so BENCHMARKS.md shows the change since the previous run and since the first.
