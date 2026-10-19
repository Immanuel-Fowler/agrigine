# `models/` — the grouped predictive models

Two documents and, after this design round, the code that implements them:

- **[INVENTORY.md](INVENTORY.md)** — every data point Agrigine keeps: coverage, whether it is an input or a target,
  how the app serves it, how it is predicted today, and which group owns it. Also the measured diagnostics
  (between-county variance, lag-1 autocorrelation, trend) that the grouping rests on.
- **[GROUPS.md](GROUPS.md)** — the 12 model groups: target definition, features, baseline, split, metric, model
  family, expected result and fallback for each.

Status: **design only.** No training code has been written yet; this file fixes the shape it will take so the next
round is mechanical. Scores still live in [BENCHMARKS.md](../BENCHMARKS.md) and describe the four-state hackathon
models, which cannot be re-run (see *Why the notebooks are being replaced* below).

## Intended package layout

```text
models/
├── INVENTORY.md       every data point (this round)
├── GROUPS.md          the grouping and the model family per group (this round)
├── README.md          this file
├── common.py          paths, year and crop lists, loaders over data/national/, daily-array helpers
├── features.py        the six shared feature blocks of GROUPS.md, built once and cached
├── groups.py          the group registry: one declarative entry per group
├── annual.py          the row builder and rolling-origin backtest for county[-crop]-year groups (1,2,3,4,8,9,10)
├── daily.py           the day-grain engines (5 drought onset, 6 in-season yield, 11 channel fade)
├── estimators.py      the candidate factory: place mean, persistence, ridge trend, HGB (squared / absolute /
│                      poisson / gamma / quantile), small MLP, two-stage occurrence x amount
├── train.py           CLI: run a group's backtest, pick winners, write scores and fitted models
├── report.py          turns models/out/*.csv into the BENCHMARKS.md tables
└── out/               scores (csv), fitted models (joblib), per-group markdown — gitignored except the scores
```

Nothing in `models/` writes into `agrigine/public/data/`. The notebooks keep that job: they read `models/out/` and
pack the app's files, which keeps the "pre-run, not hosted" design in `README.md` intact.

## What a group looks like in the registry

The point of the engine split is that each group is a declaration, not a script. Sketch:

```python
Group(
    name='crop_yield',
    grain='county_crop_year',
    horizons=(1, 2, 3),
    per_crop=True,                       # fitted separately per crop: units and seasons differ
    targets=['yield_per_acre', 'yield_irrigated', 'yield_non_irrigated'],
    target_form='pct_vs_trailing_trend', # see GROUPS.md group 1
    blocks=('static', 'lagged', 'landuse', 'season_drivers'),
    baselines=('place_mean', 'trailing_trend'),
    candidates=('ridge_trend', 'hgb', 'mlp', 'hgb_quantile'),
    metric='mae',
    min_gain=0.05,
    interval=(0.10, 0.90),
)
```

`annual.py` turns that into rows (one per place × origin year with the answer at `T + h`), runs the ten folds,
pools the residuals, picks the winner where skill ≥ `min_gain`, refits it on everything through the last year, and
writes one row per (group, target, horizon, candidate) to `models/out/scores.csv` plus the fitted winners to
`models/out/<group>.joblib`.

## CLI

```bash
python3 -m models.inventory                 # re-measure coverage and the diagnostics in INVENTORY.md
python3 -m models.train --group crop_yield  # one group, all its targets and horizons
python3 -m models.train --all               # every group that has data
python3 -m models.train --group drought_short --counties 400   # subsample for a quick check
python3 -m models.report                    # regenerate the BENCHMARKS.md tables from models/out/
```

Expected cost on 4 cores, from the row counts in [INVENTORY.md](INVENTORY.md): the annual groups (1, 2, 3, 4, 7, 9,
10) are minutes each; `drought_short` and `inseason_yield` are the hours. `--counties` exists so the code can be
verified without paying for a full national run, and a run that used it is marked as such in its scores file so a
subsampled score never gets published as a national one.

## Conventions carried over from the existing notebooks

These are deliberate and should not drift:

- Rolling-origin backtest on 2016–2025, each year predicted from earlier data only.
- A model is kept only where it beats the baseline a user would otherwise rely on, by ≥ 5% (`MIN_GAIN = 0.05`);
  otherwise the app shows the baseline and says so.
- `random_state=0` everywhere; one fit per process via `joblib.Parallel` with BLAS held to one thread
  (`threadpool_limits(1)`), large arrays passed as arguments so joblib memory-maps rather than copies.
- Missing values stay missing. Gradient boosting takes gaps natively; the MLP path gets median imputation plus
  missing-indicator columns.
- Thresholds live in one place and keep their current values: heat day Tmax ≥ 35 °C, hot night Tmin ≥ 22 °C,
  freeze Tmin ≤ 0 °C, severe drought D2+ on > 1% of the county, drought horizons 28 and 56 days, safe planting at
  ≤ 10% spring frost risk, loss = yield ≤ −10% vs trend, trailing trend needs ≥ 6 reported seasons within 15.

## Why the notebooks are being replaced

`notebooks/Agrigine_Forecasts.ipynb`, `Agrigine_Daily_Predictions.ipynb` and `Agrigine_2026_2028.ipynb` were built
on the hackathon's four-state extract and read paths the national pipeline does not write —
`data/processed/derived/freeze_dates.csv`, a `counties.geojson` beside it, and the old single app bundle
(`bundle['nWeeks']`, `c['d']`). They cannot be re-run as they stand, which is why the app currently ships no
predicted layers. The plan is not to port them cell by cell but to move the modelling into the package above and
leave the notebooks as what they are good at: loading `models/out/`, plotting, and packing the app's files.

## Reproducing the data first

Everything here reads `data/national/`, rebuilt from public sources with no account or key:

```bash
python3 pipeline/pull_all.py     # ~2 hours of downloads; MODIS runs for days (see INVENTORY.md)
python3 pipeline/derive.py       # the season, freeze and monthly tables
python3 pipeline/build_app.py    # the app's recorded files
```
