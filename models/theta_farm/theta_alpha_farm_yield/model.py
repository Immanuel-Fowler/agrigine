"""Theta Alpha (P1) and Theta Beta (P2): the farm yield model, a Python mirror of `agrigine/lib/farmmodel.ts`
(`countyEvidence`, `fitCountyEvidence`), with the same formulas, so the browser code is checked against the backtest
harness. The county forecast is evidence: an input to the farm's own model and a prior it is blended with,
w = n/(n+k) on the farm's own model, k chosen by the leave-one-season-out test on the farm from K_GRID.

Sample farms: no farm records exist in the open data, so farms are made from the county records. A farm is a county's
reported seasons from a random start year, scaled by a farm ratio (0.8–1.2), with a farm-specific drift (±1 bu/ac a
year) and noise (8% of the county yield), all drawn once with a fixed seed. The county's own yields are the farm's
county inputs, exactly as the app has them.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import data as D

K_GRID = [1, 2, 4, 8, 16, 32]
RIDGE = 1.0
N_FARMS = 400
MIN_SEASONS_SAMPLE = 12


def solve(X: np.ndarray, y: np.ndarray, ridge: float = 0.0) -> np.ndarray:
    """Least squares with ridge on every column but the first (the intercept); the TypeScript `solve`."""
    A = X.T @ X; b = X.T @ y
    A[np.arange(1, len(A)), np.arange(1, len(A))] += ridge
    try:
        return np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        return np.zeros(X.shape[1])


def county_evidence(rows: pd.DataFrame, w: float):
    """`countyEvidence(rows, w)`: returns predict(rows) and the params. rows: year, y, cy, pa, wk."""
    use = rows[rows.cy.notna()]
    ratio = use.y.sum() / max(1e-9, use.cy.sum())
    full = use[use.pa.notna() & use.wk.notna()]
    if len(full) >= 5:
        X = np.column_stack([np.ones(len(full)), full.year - 2000, full.cy, full.wk, full.pa / 10]); a, b, c, d, e = solve(X, full.y.to_numpy(float), RIDGE)
        own = lambda r: a + b * (r.year - 2000) + c * r.cy + d * r.wk.fillna(0) + e * (r.pa.fillna(0) / 10)
        params = {'intercept': a, 'per_year': b, 'per_county_bu': c, 'per_drought_week': d, 'per_10pct_rain': e}
    else:
        own = lambda r: ratio * r.cy
        params = {'intercept': 0.0, 'per_year': 0.0, 'per_county_bu': ratio, 'per_drought_week': 0.0, 'per_10pct_rain': 0.0}
    predict = lambda r: np.where(r.cy.notna(), w * own(r) + (1 - w) * ratio * r.cy, np.nan)
    return predict, {**params, 'ratio': ratio, 'w': w}


def leave_one_out(fit, rows: pd.DataFrame) -> dict:
    """`leaveOneOut`: MAE of the fitter on each held-out season, and the farm-average baseline."""
    err = base = 0.0; resid = []
    for j in range(len(rows)):
        rest = rows.drop(rows.index[j]); predict, _ = fit(rest)
        e = float(rows.y.iloc[j] - np.asarray(predict(rows.iloc[[j]]), float)[0])
        resid.append(e); err += abs(e); base += abs(rows.y.iloc[j] - rest.y.mean())
    return {'mae': err / len(rows), 'baselineMae': base / len(rows), 'rmse': float(np.sqrt(np.mean(np.square(resid)))) if resid else float('nan')}


def fit_county_evidence(rows: pd.DataFrame, slider: float | None = None) -> dict:
    """`fitCountyEvidence`: k by the test, w = n/(n+k) (or the slider), the leave-one-out scores at the tested weight."""
    n = len(rows)
    best = None
    for k in K_GRID:
        loo = leave_one_out(lambda r, k=k: county_evidence(r, len(r) / (len(r) + k)), rows)
        if best is None or loo['mae'] < best[1]['mae']:
            best = (k, loo)
    k, loo = best; tested = n / (n + k)
    w = min(1.0, max(0.0, slider)) if slider is not None else tested
    slider_loo = loo if w == tested else leave_one_out(lambda r: county_evidence(r, w), rows)
    return {'k': k, 'w': w, 'w_tested': tested, 'mae': loo['mae'], 'baselineMae': loo['baselineMae'], 'rmse': loo['rmse'],
            'skill': 1 - loo['mae'] / loo['baselineMae'] if loo['baselineMae'] > 0 else 0.0,
            'slider_mae': slider_loo['mae'], 'slider_skill': 1 - slider_loo['mae'] / slider_loo['baselineMae'] if slider_loo['baselineMae'] > 0 else 0.0}


def ratio_model_loo(rows: pd.DataFrame) -> dict:
    """The hackathon's 'follow the county' model, for comparison: ratio × county yield."""
    def fit(r):
        use = r[r.cy.notna()]; ratio = use.y.sum() / max(1e-9, use.cy.sum())
        return (lambda q: ratio * q.cy), {'ratio': ratio}
    return leave_one_out(fit, rows)


def own_trend_loo(rows: pd.DataFrame) -> dict:
    def fit(r):
        X = np.column_stack([np.ones(len(r)), r.year - 2000]); a, b = solve(X, r.y.to_numpy(float))
        return (lambda q: a + b * (q.year - 2000)), {'intercept': a, 'per_year': b}
    return leave_one_out(fit, rows)


def sample_farms(seed: int = 0, n_farms: int = N_FARMS) -> list[dict]:
    """Farms made from county records (see the module docstring)."""
    rng = np.random.default_rng(seed)
    s = D.season(); s = s[s.status.eq('reported') & s.yield_per_acre.notna()]
    counts = s.groupby(['fips', 'crop']).size(); eligible = counts[counts >= MIN_SEASONS_SAMPLE].index.to_list()
    picks = rng.choice(len(eligible), size=min(n_farms, len(eligible)), replace=False)
    farms = []
    for j in picks:
        fips, crop = eligible[j]
        g = s[s.fips.eq(fips) & s.crop.eq(crop)].sort_values('year')
        start = int(rng.integers(0, max(1, len(g) - 6)))        # 6–26 seasons
        g = g.iloc[start:]
        ratio = rng.uniform(0.8, 1.2); drift = rng.uniform(-1, 1); noise = rng.normal(0, 0.08, len(g))
        y = g.yield_per_acre.to_numpy() * ratio * (1 + noise) + drift * (g.year.to_numpy() - g.year.iloc[0])
        farms.append({'fips': fips, 'crop': crop, 'rows': pd.DataFrame({'year': g.year.to_numpy(), 'y': y, 'cy': g.yield_per_acre.to_numpy(), 'pa': g.precip_anomaly_pct.to_numpy(), 'wk': g.weeks_in_d2_plus.to_numpy()})})
    return farms
