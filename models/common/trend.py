"""Vectorized per-place trends on a wide [place × year] table: OLS lines, Poisson log-linear lines, and slope shrinkage
toward a group (state or climate region) median. Used by the season-weather and freeze models."""
from __future__ import annotations

import numpy as np
import pandas as pd


def ols(wide: np.ndarray, years: np.ndarray, through: int, min_pts: int = 6):
    """Line per row over the columns with year ≤ through. Returns (level at `through`, slope, n, mean); NaN where n < min_pts.
    Values at NaN are skipped."""
    m = (years <= through)[None, :] & np.isfinite(wide)
    x = np.where(m, (years - through)[None, :], 0.0); v = np.where(m, wide, 0.0)
    n = m.sum(1).astype(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        xm = x.sum(1) / n; vm = v.sum(1) / n
        sxx = (m * (x - xm[:, None]) ** 2).sum(1); sxy = (m * (x - xm[:, None]) * (v - vm[:, None])).sum(1)
        slope = sxy / sxx
        level = vm - slope * xm
    ok = (n >= min_pts) & np.isfinite(slope)
    slope = np.where(ok, slope, np.nan); level = np.where(ok, level, np.nan)
    return level, slope, n, np.where(n > 0, vm, np.nan)


def poisson(wide: np.ndarray, years: np.ndarray, through: int, min_pts: int = 6, iters: int = 25):
    """log μ = a + b·(year − through) per row by Newton's method, vectorized. Returns (a, b, n)."""
    m = (years <= through)[None, :] & np.isfinite(wide)
    x = np.where(m, (years - through)[None, :], 0.0); c = np.where(m, wide, 0.0)
    n = m.sum(1).astype(float)
    with np.errstate(invalid='ignore', divide='ignore', over='ignore'):
        a = np.log(np.maximum(c.sum(1) / np.maximum(n, 1), 1e-3)); b = np.zeros_like(a)
        for _ in range(iters):
            mu = np.where(m, np.exp(a[:, None] + b[:, None] * x), 0.0)
            g0 = (c - mu).sum(1); g1 = ((c - mu) * x).sum(1)
            h00 = mu.sum(1); h01 = (mu * x).sum(1); h11 = (mu * x * x).sum(1)
            det = h00 * h11 - h01 ** 2
            da = (h11 * g0 - h01 * g1) / det; db = (h00 * g1 - h01 * g0) / det
            da = np.clip(np.nan_to_num(da), -1, 1); db = np.clip(np.nan_to_num(db), -0.2, 0.2)
            a = a + da; b = b + db
    ok = (n >= min_pts) & np.isfinite(a) & np.isfinite(b)
    return np.where(ok, a, np.nan), np.where(ok, b, np.nan), n


def shrink(slope: np.ndarray, n: np.ndarray, group: np.ndarray, k: float) -> np.ndarray:
    """Empirical-Bayes style: w = n/(n+k) on the row's own slope, the rest on its group's median slope."""
    s = pd.Series(slope); g = s.groupby(group).transform('median').to_numpy()
    g = np.where(np.isfinite(g), g, np.nanmedian(slope))
    w = n / (n + k)
    return np.where(np.isfinite(slope), w * slope + (1 - w) * g, g)


def wide_table(df: pd.DataFrame, value: str, years: list[int], index='fips') -> tuple[np.ndarray, np.ndarray]:
    """[place × year] float array plus the place index, from a long table."""
    w = df.pivot_table(index=index, columns='year', values=value, aggfunc='first').reindex(columns=years)
    return w.to_numpy(float), w.index.to_numpy()
