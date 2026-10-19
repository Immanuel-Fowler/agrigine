"""Alpha Beta (Y1): yield trend 1–3 seasons ahead.

Robust (Huber) trend through the county's last 15 reported seasons, with the slope shrunk toward the state's median
slope in proportion to how few seasons the county has: slope = w·county + (1−w)·state, w = n / (n + k). The level is
the county's own. Counties with too few seasons for a trend get the state slope through their mean.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor

from models.common import data as D

WINDOW, MIN_PTS = 15, 6


def rows_for(crop: str, L: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """One row per county and origin year T with the answer at T + horizon (NaN when not reported)."""
    g = L[L.crop.eq(crop)].copy()
    g['target_year'] = g.year + horizon
    ans = g[['fips', 'year', 'y_t0']].rename(columns={'year': 'target_year', 'y_t0': 'y'})
    g = g.merge(ans, on=['fips', 'target_year'], how='left')
    reg = dict(zip(D.counties().fips, D.counties().region))
    g['region'] = g.fips.map(reg)
    return g


def huber_lines(crop: str, L: pd.DataFrame, origins=range(2015, D.LAST_YEAR + 1)) -> pd.DataFrame:
    """Robust trailing line per county and origin year: level at T and slope, from the reported seasons in
    (T−15, T]. Looks back only, so it is the same in every fold; computed once per crop and cached."""
    CACHE = D.OUT / 'blocks'; CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f'huber_{crop}.parquet'
    if p.exists():
        return pd.read_parquet(p)
    from models.common.parallel import delayed, run, single_thread
    g = L[L.crop.eq(crop)]
    wide = g.pivot_table(index='fips', columns='year', values='y_t0', aggfunc='first').reindex(columns=D.YEARS)
    Y = wide.to_numpy(float); fips = wide.index.to_numpy(); yrs = np.array(D.YEARS, float)

    def one(block):
        with single_thread():
            out = []
            for gi in block:
                y = Y[gi]
                for T in origins:
                    m = np.isfinite(y) & (yrs <= T) & (yrs > T - WINDOW)
                    n = int(m.sum())
                    if n < MIN_PTS:
                        out.append((fips[gi], T, np.nan, np.nan, n)); continue
                    x = (yrs[m] - T)[:, None]
                    if n >= 8:
                        h = HuberRegressor(epsilon=1.35, alpha=1e-4, max_iter=200).fit(x, y[m])
                        out.append((fips[gi], T, float(h.intercept_), float(h.coef_[0]), n))
                    else:
                        b, a = np.polyfit(x[:, 0], y[m], 1); out.append((fips[gi], T, float(a), float(b), n))
            return out
    blocks = np.array_split(np.arange(len(fips)), 32)
    rows = [r for part in run(delayed(one)(b) for b in blocks) for r in part]
    df = pd.DataFrame(rows, columns=['fips', 'year', 'h_level', 'h_slope', 'h_n'])
    df.to_parquet(p, index=False)
    return df


class YieldTrend:
    """The county lines are precomputed (they only look back); fit just remembers the crop and k.
    `variant` 'huber' uses the robust lines with shrinkage k; 'ols' is the plain trailing OLS line (k = ∞, no shrinkage),
    the hackathon's county_trend, kept as a candidate so the backtest can say whether robustness and shrinkage help."""

    def __init__(self, k: float = 6.0, crop: str | None = None, lines: pd.DataFrame | None = None, variant: str = 'huber'):
        self.k, self.crop, self.lines, self.variant = k, crop, lines, variant

    def fit(self, train: pd.DataFrame, horizon: int):
        return self

    def predict(self, test: pd.DataFrame, horizon: int) -> np.ndarray:
        if self.variant == 'ols':
            trend = (test.trend_level + test.trend_slope * horizon).to_numpy(float)
            fallback = test.mean_through.to_numpy(float) + test.state_slope.fillna(0).to_numpy(float) * horizon
            return np.where(np.isfinite(trend), trend, np.where(test.n_through.to_numpy() > 0, fallback, np.nan))
        t = test.merge(self.lines, on=['fips', 'year'], how='left')
        state_slope = t.state_slope.fillna(0.0).to_numpy(float)
        n = t.h_n.fillna(0).to_numpy(float)
        w = n / (n + self.k)
        slope = w * t.h_slope.fillna(0).to_numpy(float) + (1 - w) * state_slope
        trend = t.h_level.to_numpy(float) + slope * horizon
        # Too few seasons for a line: the state's slope through whatever mean the county has.
        fallback = t.mean_through.to_numpy(float) + state_slope * horizon
        return np.where(np.isfinite(trend), trend, np.where(t.n_through.to_numpy() > 0, fallback, np.nan))


def baseline_expanding_mean(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """What the app showed before: the county's average so far."""
    return test.mean_through.to_numpy(float)


def baseline_ols_trend(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """The plain OLS trailing trend extended h years, no shrinkage (the hackathon's county_trend), with the same
    thin-county fallback the model uses, so the two are scored on the same rows."""
    h = (test.target_year - test.year).to_numpy(float)
    trend = (test.trend_level + test.trend_slope * h).to_numpy(float)
    fallback = test.mean_through.to_numpy(float) + test.state_slope.fillna(0).to_numpy(float) * h
    return np.where(np.isfinite(trend), trend, np.where(test.n_through.to_numpy() > 0, fallback, np.nan))
