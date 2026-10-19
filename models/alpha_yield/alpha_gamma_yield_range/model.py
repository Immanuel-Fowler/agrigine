"""Alpha Gamma (Y2): the yield range. q10 and q90 of the anomaly (% vs Alpha Beta's served trend) h seasons ahead.

Quantile gradient boosting (LightGBM, objective=quantile) per crop, counties pooled. Features describe how risky a
county is: its own volatility, irrigation, soil, productivity, region. The baseline is the county's own empirical
q10/q90 of past anomalies, which is what a careful person would use without a model.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import data as D

FEATURES = ['volatility', 'n_through', 'irrigated_share', 'droughty_pct', 'aws_100cm_mm', 'nccpi', 'lat', 'lon', 'h', 'region_code']
PARAMS = dict(num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=400, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, random_state=0, n_jobs=8)
NCCPI_COL = {'corn': 'nccpi_corn', 'soybeans': 'nccpi_soy', 'wheat': 'nccpi_sg', 'sorghum': 'nccpi_corn', 'cotton': 'nccpi_cotton', 'rice': 'nccpi_corn'}


def rows_for(crop: str, L: pd.DataFrame, S: pd.DataFrame, U: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """One row per county and origin year T. y = anomaly (%) of the reported yield at T+h against the OLS trailing
    trend known at T (the line Alpha Beta serves), so the range is around what the app shows."""
    g = L[L.crop.eq(crop)].copy()
    g['target_year'] = g.year + horizon
    ans = g[['fips', 'year', 'y_t0']].rename(columns={'year': 'target_year', 'y_t0': 'y_future'})
    g = g.merge(ans, on=['fips', 'target_year'], how='left')
    exp = g.trend_level + g.trend_slope * horizon
    g['expected'] = np.where(np.isfinite(exp), exp, g.mean_through + g.state_slope.fillna(0) * horizon)
    g['y'] = np.where(g.expected > 0, (g.y_future / g.expected - 1) * 100, np.nan)
    g['h'] = horizon
    s = S[['fips', 'region', 'lat', 'lon', 'aws_100cm_mm', 'droughty_pct', NCCPI_COL[crop]]].rename(columns={NCCPI_COL[crop]: 'nccpi'})
    g = g.merge(s, on='fips', how='left')
    u = U[U.crop.eq(crop)][['fips', 'year', 'irrigated_share']]
    g = g.merge(u, on=['fips', 'year'], how='left')
    g['region_code'] = g.region.astype('category').cat.codes
    # The county's own past anomalies through T, for the baseline quantiles.
    return g


def past_anomalies(crop: str, L: pd.DataFrame) -> pd.DataFrame:
    """Anomaly of each reported season against the trailing trend known the year before: the county's history of surprises."""
    g = L[L.crop.eq(crop)][['fips', 'year', 'y_t0', 'trend_level', 'trend_slope', 'mean_through', 'state_slope']].copy()
    prev = g[['fips', 'year', 'trend_level', 'trend_slope', 'mean_through', 'state_slope']].assign(year=lambda d: d.year + 1).rename(columns={'trend_level': 'l', 'trend_slope': 's', 'mean_through': 'm', 'state_slope': 'ss'})
    g = g[['fips', 'year', 'y_t0']].merge(prev, on=['fips', 'year'], how='left')
    exp = np.where(np.isfinite(g.l), g.l + g.s, g.m + g.ss.fillna(0))
    g['anom'] = np.where(exp > 0, (g.y_t0 / exp - 1) * 100, np.nan)
    return g[['fips', 'year', 'anom']]


class YieldRange:
    """Quantile boosting, then conformal calibration (CQR): the models are fitted on all but the latest known answer
    year, and the band is widened by the constant that makes that year's coverage 80%. Quantile trees alone run
    under-dispersed on heavy-tailed seasons; the calibration fixes the width without touching the shape."""

    def __init__(self, alphas=(0.1, 0.9), conformal=True):
        self.alphas = alphas
        self.conformal = conformal
        self.models = {}
        self.q = 0.0

    def fit(self, train: pd.DataFrame, horizon: int):
        import lightgbm as lgb
        last = train.target_year.max()
        cal = train[train.target_year.eq(last)] if self.conformal else train.iloc[:0]
        fit_rows = train[train.target_year.lt(last)] if self.conformal and len(cal) >= 50 else train
        X = fit_rows[FEATURES]; y = fit_rows.y
        for a in self.alphas:
            self.models[a] = lgb.LGBMRegressor(objective='quantile', alpha=a, **PARAMS).fit(X, y)
        if self.conformal and len(cal) >= 50:
            lo, hi = self.models[self.alphas[0]].predict(cal[FEATURES]), self.models[self.alphas[1]].predict(cal[FEATURES])
            e = np.maximum(lo - cal.y.to_numpy(), cal.y.to_numpy() - hi)
            target = self.alphas[1] - self.alphas[0]
            self.q = float(np.quantile(e[np.isfinite(e)], target))
        return self

    def predict(self, test: pd.DataFrame, horizon: int) -> np.ndarray:
        # The point prediction is the trend (0% anomaly); the range is what this model adds.
        return np.zeros(len(test))

    def predict_interval(self, test: pd.DataFrame, horizon: int):
        X = test[FEATURES]
        return self.models[self.alphas[0]].predict(X) - self.q, self.models[self.alphas[1]].predict(X) + self.q


def baseline_quantiles(hist: pd.DataFrame, test: pd.DataFrame, alphas=(0.1, 0.9)) -> tuple[np.ndarray, np.ndarray]:
    """The county's own q10/q90 of anomalies through the origin year (at least 5 seasons; else the crop's pooled quantiles)."""
    lo = np.full(len(test), np.nan); hi = np.full(len(test), np.nan)
    pooled = hist.anom.dropna()
    plo, phi = np.quantile(pooled, alphas[0]), np.quantile(pooled, alphas[1])
    by = {f: g for f, g in hist.groupby('fips')}
    for i, r in enumerate(test.itertuples()):
        g = by.get(r.fips)
        a = g[g.year <= r.year].anom.dropna() if g is not None else pd.Series(dtype=float)
        if len(a) >= 5:
            lo[i], hi[i] = np.quantile(a, alphas[0]), np.quantile(a, alphas[1])
        else:
            lo[i], hi[i] = plo, phi
    return lo, hi
