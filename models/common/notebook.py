"""Builds and executes `notebook.ipynb` for a model from its card, scores, backtest and README, so the notebook opens with
the results embedded and reads in a few minutes: the card, the score tables, skill charts, the error distribution, the
by-region table, the README's reasoning, and a cell to re-run the model.

    python -m models.common.notebook alpha_beta            # one model (the outputs slug)
    python -m models.common.notebook --all                 # every model with a card
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from . import data as D

# outputs slug → (model folder, module path, backtest files, plot kind)
MODELS = {
    'alpha_beta': ('alpha_yield/alpha_beta_yield_trend', 'models.alpha_yield.alpha_beta_yield_trend.run', ['backtest.parquet'], 'point'),
    'alpha_gamma': ('alpha_yield/alpha_gamma_yield_range', 'models.alpha_yield.alpha_gamma_yield_range.run', ['backtest.parquet'], 'interval'),
    'beta_beta': ('beta_land/beta_beta_planted_acres', 'models.beta_land.beta_beta_planted_acres.run', ['backtest.parquet'], 'point'),
    'beta_gamma': ('beta_land/beta_gamma_harvest_production', 'models.beta_land.beta_gamma_harvest_production.run', ['backtest.parquet'], 'point'),
    'gamma_beta': ('gamma_climate/gamma_beta_season_temperature', 'models.gamma_climate.gamma_beta_season_temperature.run', [], 'none'),
    'gamma_gamma': ('gamma_climate/gamma_gamma_rain_distribution', 'models.gamma_climate.gamma_gamma_rain_distribution.run', [f'backtest_{c}.parquet' for c in D.CROPS], 'rain'),
    'epsilon_alpha': ('epsilon_frost/epsilon_alpha_freeze_dates', 'models.epsilon_frost.epsilon_alpha_freeze_dates.run', ['backtest.parquet'], 'freeze'),
    'alpha_delta': ('alpha_yield/alpha_delta_yield_nowcast', 'models.alpha_yield.alpha_delta_yield_nowcast.run', [f'backtest_{c}.parquet' for c in D.CROPS], 'nowcast'),
    'alpha_epsilon': ('alpha_yield/alpha_epsilon_loss_warning', 'models.alpha_yield.alpha_epsilon_loss_warning.run', [f'backtest_{c}.parquet' for c in D.CROPS], 'warning'),
    'delta_delta': ('delta_drought/delta_delta_soil_moisture', 'models.delta_drought.delta_delta_soil_moisture.run', [], 'none'),
    'delta_gamma': ('delta_drought/delta_gamma_drought_path', 'models.delta_drought.delta_gamma_drought_path.run', [], 'none'),
    'epsilon_beta': ('epsilon_frost/epsilon_beta_frost_risk', 'models.epsilon_frost.epsilon_beta_frost_risk.run', [], 'none'),
    'theta_alpha': ('theta_farm/theta_alpha_farm_yield', 'models.theta_farm.theta_alpha_farm_yield.run', ['backtest.parquet'], 'none'),
    'theta_beta': ('theta_farm/theta_beta_trust_slider', 'models.theta_farm.theta_beta_trust_slider.run', [], 'none'),
    'zeta_beta': ('zeta_risk/zeta_beta_insurance_risk', 'models.zeta_risk.zeta_beta_insurance_risk.run', [], 'none'),
    'beta_delta': ('beta_land/beta_delta_irrigated_share', 'models.beta_land.beta_delta_irrigated_share.run', [], 'none'),
    'delta_epsilon': ('delta_drought/delta_epsilon_season_drought', 'models.delta_drought.delta_epsilon_season_drought.run', ['backtest.parquet'], 'none'),
    'zeta_gamma': ('zeta_risk/zeta_gamma_storm_frequency', 'models.zeta_risk.zeta_gamma_storm_frequency.run', [], 'none'),
    'delta_beta': ('delta_drought/delta_beta_drought_chance', 'models.delta_drought.delta_beta_drought_chance.run', ['backtest_4w.parquet', 'backtest_8w.parquet'], 'chance'),
}

SETUP = '''import json, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
warnings.filterwarnings('ignore')
plt.rcParams.update({'figure.dpi': 110, 'axes.spines.top': False, 'axes.spines.right': False})
REPO = Path.cwd() if (Path.cwd() / 'models').exists() else Path.cwd().parents[2]
OUT = REPO / 'models' / 'outputs' / '{slug}'
card = json.loads((OUT / 'card.json').read_text())
print(card['code'], '·', card['name'], '· run', card['run_at'][:16].replace('T', ' '), '· %.0f s on' % card['seconds'], card['hardware'])'''

SCORES = '''rows = []
for target, byh in card['scores'].items():
    for h, s in byh.items():
        rows.append({'target': target, 'horizon': h, **{k: v for k, v in s.items() if isinstance(v, (int, float, str)) and k not in ('unit',)}})
scores = pd.DataFrame(rows)
err_cols = [c for c in scores.columns if c.endswith('_model') or c.endswith('_baseline')]
pd.set_option('display.width', 200); pd.set_option('display.max_columns', 40)
scores.round(3)'''

SKILL_PLOT = '''fig, ax = plt.subplots(figsize=(9, max(2.5, 0.28 * len(scores))))
lab = scores.target + ' · h' + scores.horizon.astype(str)
col = ['#2a7f3f' if d == 'model' else '#b0b0b0' for d in scores.decision]
ax.barh(lab, scores.skill * 100, color=col)
ax.axvline(5, color='#c0392b', lw=1, ls='--'); ax.axvline(0, color='k', lw=0.8)
ax.set_xlabel('skill vs baseline, % (green serves; the dashed line is the 5% rule)'); ax.invert_yaxis()
plt.tight_layout(); plt.show()'''

REGION = '''reg = []
for target, byh in card.get('by_region', {}).items():
    for h, byr in byh.items():
        for r, s in byr.items():
            reg.append({'target': target, 'horizon': h, 'region': r, **{k: v for k, v in s.items() if isinstance(v, (int, float))}})
reg = pd.DataFrame(reg)
if len(reg):
    piv = reg.pivot_table(index=['target', 'horizon'], columns='region', values='skill')
    display((piv * 100).round(0).fillna('').astype(str).replace('nan', ''))
else:
    print('no by-region scores for this model')'''

PLOTS = {
    'point': '''bt = pd.read_parquet(OUT / 'backtest.parquet')
print(f'{len(bt):,} held-out predictions, {bt.target_year.min()}–{bt.target_year.max()}')
h1 = bt[bt.h.eq(bt.h.min())] if 'h' in bt else bt
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
for col, c in (('pred', '#2a7f3f'), ('base', '#888')):
    err = (h1[col] - h1.y)
    axes[0].hist(err.clip(err.quantile(.01), err.quantile(.99)), bins=60, alpha=.6, color=c, label='model' if col == 'pred' else 'baseline')
axes[0].set_title('error distribution, nearest horizon'); axes[0].legend(); axes[0].set_xlabel('prediction − actual')
by_year = h1.groupby('target_year').apply(lambda g: pd.Series({'model': (g.pred - g.y).abs().mean(), 'baseline': (g.base - g.y).abs().mean()}))
by_year.plot(ax=axes[1], marker='o', color=['#2a7f3f', '#888']); axes[1].set_title('MAE by test year'); axes[1].set_ylabel('MAE')
plt.tight_layout(); plt.show()''',
    'interval': '''bt = pd.read_parquet(OUT / 'backtest.parquet')
print(f'{len(bt):,} held-out ranges')
h1 = bt[bt.h.eq(bt.h.min())]
cov = h1.groupby(['crop', 'target_year']).apply(lambda g: pd.Series({'model': ((g.y >= g.lo) & (g.y <= g.hi)).mean(), 'baseline': ((g.y >= g.blo) & (g.y <= g.bhi)).mean()}))
fig, ax = plt.subplots(figsize=(10, 4))
for crop, g in cov.groupby(level=0):
    ax.plot(g.index.get_level_values(1), g.model, marker='o', label=crop)
ax.axhline(0.8, color='#c0392b', ls='--', lw=1); ax.set_ylim(0.4, 1); ax.set_title('coverage of the 80% band by test year (model)'); ax.legend(ncol=3)
plt.tight_layout(); plt.show()
fig, ax = plt.subplots(figsize=(10, 4))
w = h1.assign(width=h1.hi - h1.lo, bwidth=h1.bhi - h1.blo).groupby('crop')[['width', 'bwidth']].mean()
w.plot.bar(ax=ax, color=['#2a7f3f', '#888']); ax.set_ylabel('band width, % of trend'); ax.set_title('average band width: model vs the county\\'s own quantiles'); ax.legend(['model', 'baseline'])
plt.tight_layout(); plt.show()''',
    'rain': '''parts = [pd.read_parquet(p).assign(crop=p.stem.split('_')[1]) for p in OUT.glob('backtest_*.parquet')]
bt = pd.concat(parts); print(f'{len(bt):,} held-out seasons (horizon 1)')
fig, ax = plt.subplots(figsize=(10, 4))
cov = bt.groupby(['crop', 'target_year']).apply(lambda g: ((g.y >= g.pool10) & (g.y <= g.pool90)).mean())
for crop, g in cov.groupby(level=0):
    ax.plot(g.index.get_level_values(1), g.values, marker='o', label=crop)
ax.axhline(0.8, color='#c0392b', ls='--', lw=1); ax.set_title('coverage of the p10–p90 band by test year'); ax.legend(ncol=3)
plt.tight_layout(); plt.show()''',
    'freeze': '''bt = pd.read_parquet(OUT / 'backtest.parquet')
h1 = bt[bt.h.eq(1)]
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
for ax, (t, g) in zip(axes, h1.groupby('target')):
    e = g.y - g.b50
    ax.hist(e.clip(-40, 40), bins=60, color='#888'); ax.set_title(f'{t}: actual − county median (days)'); ax.axvline(0, color='k', lw=.8)
plt.tight_layout(); plt.show()
miss = h1.groupby(['target', 'target_year']).apply(lambda g: (g.y > g.b90).mean() if g.name[0] == 'spring' else (g.y < g.b10).mean())
display((miss.unstack(0) * 100).round(1).rename(columns=lambda c: f'{c}: safe-date miss %'))''',
    'chance': '''for name in ('4w', '8w'):
    p = OUT / f'backtest_{name}.parquet'
    if not p.exists(): continue
    bt = pd.read_parquet(p)
    bins = np.clip((bt.pred * 10).astype(int), 0, 9)
    rel = bt.groupby(bins).apply(lambda g: pd.Series({'mean_pred': g.pred.mean(), 'observed': g.y.mean(), 'n': len(g)}))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot([0, 1], [0, 1], color='#888', ls='--'); axes[0].plot(rel.mean_pred, rel.observed, marker='o', color='#2a7f3f')
    axes[0].set_xlabel('predicted chance'); axes[0].set_ylabel('observed share'); axes[0].set_title(f'reliability, {name} (every held-out day 2016–2025)')
    by_year = bt.groupby('year').apply(lambda g: pd.Series({'model': ((g.pred - g.y) ** 2).mean(), 'usual rate': ((g.usual - g.y) ** 2).mean(), 'same as now': ((g.same - g.y) ** 2).mean()}))
    by_year.plot(ax=axes[1], marker='o'); axes[1].set_title(f'Brier by test year, {name}'); axes[1].set_ylabel('Brier (lower is better)')
    plt.tight_layout(); plt.show()''',
    'nowcast': '''fig, ax = plt.subplots(figsize=(10, 4.5))
for p in sorted(OUT.glob('backtest_*.parquet')):
    bt = pd.read_parquet(p); crop = p.stem.split('_')[1]
    q = bt.assign(b=(bt.frac * 20).astype(int) / 20).groupby('b').apply(lambda g: 1 - (g.pred - g.y).abs().mean() / g.y.abs().mean())
    ax.plot(q.index * 100, q.values * 100, marker='.', label=crop)
ax.axhline(0, color='k', lw=.8); ax.axhline(5, color='#c0392b', ls='--', lw=1); ax.set_xlabel('% of the season elapsed'); ax.set_ylabel('skill vs the trend, %')
ax.set_title('the skill curve: how much the nowcast beats the trend as the season unfolds (held-out 2016–2025)'); ax.legend(ncol=3)
plt.tight_layout(); plt.show()''',
    'warning': '''for p in sorted(OUT.glob('backtest_*.parquet')):
    bt = pd.read_parquet(p); crop = p.stem.split('_')[1]
    end = bt[bt.dos.eq(bt.groupby('year').dos.transform('max'))]
    bins = np.clip((end.pred * 10).astype(int), 0, 9)
    rel = end.groupby(bins).apply(lambda g: pd.Series({'mean_pred': g.pred.mean(), 'observed': g.loss.mean(), 'n': len(g)}))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    axes[0].plot([0, 1], [0, 1], color='#888', ls='--'); axes[0].plot(rel.mean_pred, rel.observed, marker='o', color='#2a7f3f')
    axes[0].set_title(f'{crop}: reliability at season end'); axes[0].set_xlabel('predicted chance of a loss'); axes[0].set_ylabel('observed share')
    q = bt.assign(b=(bt.frac * 10).astype(int) / 10).groupby('b').apply(lambda g: pd.Series({'model': ((g.pred - g.loss) ** 2).mean(), 'D2+ list': ((g.d2_now.fillna(0) - g.loss) ** 2).mean(), 'loss rate': ((g.rate - g.loss) ** 2).mean()}))
    q.plot(ax=axes[1], marker='.'); axes[1].set_title(f'{crop}: Brier through the season'); axes[1].set_xlabel('share of the season elapsed')
    plt.tight_layout(); plt.show()''',
    'none': "print('This model keeps no row-level backtest file; its scores are the tables above.')",
}


def readme_reasoning(folder: Path) -> str:
    """The README's result narrative: every paragraph from 'What the backtest said' to the Files section."""
    t = (folder / 'README.md').read_text()
    m = re.search(r'(\*\*What the backtest said\.\*\*.*?)(?=\n## Files)', t, re.S)
    return m.group(1).strip() if m else ''


def build(slug: str, execute: bool = True) -> Path:
    folder_rel, module, backtests, kind = MODELS[slug]
    folder = D.REPO / 'models' / folder_rel
    card = json.loads((D.OUT / slug / 'card.json').read_text())
    nb = new_notebook()
    feats = ', '.join(f'`{f}`' for f in card['features'])
    nb.cells.append(new_markdown_cell(
        f"# {card['code']} · {card['name']}\n\nWorking id **{card['working_id']}** · family {card['family']} · generated from the model card, scores and backtest in "
        f"`models/outputs/{slug}/` by `python -m models.common.notebook {slug}`. The code is `{folder_rel}/model.py` and `run.py`; this notebook reads what the last run wrote.\n\n"
        f"| | |\n|---|---|\n| Algorithm | {card['algorithm']} |\n| Target | {card['target']} |\n| Grain / horizon | {card['grain']}; {card['horizon']} |\n| Features | {feats} |\n"
        f"| Method | {card['method']} |\n| Baseline | {card['baseline']} |\n| Test | {card['test']} |\n\n"
        f"The rule for every model: a rolling-origin backtest over 2016–2025 (train on answers ≤ Y − h, test on Y), skill = 1 − error(model) ÷ error(baseline), "
        f"and the model serves the app only at +5% or better (`models/common/metrics.py`)."))
    nb.cells.append(new_code_cell(SETUP.replace('{slug}', slug)))
    nb.cells.append(new_markdown_cell("## Scores\n\nOne row per target and horizon, pooled over the ten test years. `decision` is what the app shows."))
    nb.cells.append(new_code_cell(SCORES))
    nb.cells.append(new_code_cell(SKILL_PLOT))
    nb.cells.append(new_markdown_cell("## By climate region\n\nSkill (%) per NOAA climate region: where the pooled number hides a region that gains or loses."))
    nb.cells.append(new_code_cell(REGION))
    nb.cells.append(new_markdown_cell("## The held-out predictions"))
    nb.cells.append(new_code_cell(PLOTS[kind]))
    reasoning = readme_reasoning(folder)
    if reasoning:
        nb.cells.append(new_markdown_cell("## What the backtest said\n\n" + reasoning))
    if card.get('notes'):
        nb.cells.append(new_markdown_cell("## Notes from the run\n\n" + '\n'.join(f'- {n}' for n in card['notes'])))
    nb.cells.append(new_markdown_cell(f"## Re-run\n\nFrom the repo root, in the `notebooks/.venv` environment. The run appends to `models/outputs/history/{slug}/`, so "
                                      f"`python -m models.common.registry --benchmarks > BENCHMARKS.md` then shows the change against this run."))
    nb.cells.append(new_code_cell(f"# !python -m {module}\n# !python -m models.common.notebook {slug}   # then rebuild this notebook from the new outputs"))
    nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3 (notebooks/.venv)', 'language': 'python'}
    if execute:
        NotebookClient(nb, timeout=600, kernel_name='python3', resources={'metadata': {'path': str(D.REPO)}}).execute()
    out = folder / 'notebook.ipynb'
    nbformat.write(nb, out)
    return out


if __name__ == '__main__':
    slugs = [s for s in MODELS if (D.OUT / s / 'card.json').exists()] if '--all' in sys.argv else [a for a in sys.argv[1:] if not a.startswith('-')]
    for s in slugs:
        print(f'{s}: {build(s, execute="--no-exec" not in sys.argv)}', flush=True)
