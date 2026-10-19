"""Epsilon Alpha (F1): last spring freeze and first fall freeze as date distributions that drift with the year.

Two candidates. `shift`: the county's flat quantiles moved by a shrunk linear trend in the date (the same trend machinery
as Gamma Beta), so the whole distribution drifts with the year. `lgbm`: quantile LightGBM (α = 0.1, 0.5, 0.9) on the day of
year with the year as an input, conformally widened on the latest known year. Features for lgbm: year, latitude,
longitude, the county's own history quantiles through the origin, its history mean (a Tmin proxy), the neighbors' mean,
the climate region. Counties with a short freeze record borrow their neighbors' history quantiles.
Baseline: the county's flat empirical quantiles through the origin.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import data as D, trend as T

ALPHAS = (0.1, 0.5, 0.9)
TARGETS = {'spring': 'last_spring_freeze_doy', 'fall': 'first_fall_freeze_doy'}
YEARS = np.array(D.YEARS)
FEATURES = ['target_year', 'lat', 'lon', 'region_code', 'h10', 'h50', 'h90', 'hmean', 'n_through', 'nb_mean']
PARAMS = dict(num_leaves=15, min_data_in_leaf=200, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, verbose=-1, random_state=0, n_jobs=8)
MIN_SEASONS = 8


def history_at(wide: np.ndarray, through: int, nb: np.ndarray):
    """Quantiles, mean and count of the record ≤ through per row; the neighbors' mean too."""
    m = (YEARS <= through)[None, :] & np.isfinite(wide); v = np.where(m, wide, np.nan)
    n = m.sum(1)
    with np.errstate(invalid='ignore'):
        q = np.nanquantile(np.where(n[:, None] > 0, v, np.nan), ALPHAS, axis=1).T
        mean = np.nanmean(v, 1)
    nb_mean = np.nanmean(np.stack([mean[nb[:, j]] for j in range(nb.shape[1])], 1), 1)
    # Thin records borrow the neighbors' quantiles.
    thin = n < MIN_SEASONS
    pooled = np.concatenate([v] + [v[nb[:, j]] for j in range(nb.shape[1])], 1)
    pq = np.nanquantile(pooled, ALPHAS, axis=1).T
    q = np.where(thin[:, None], pq, q); mean = np.where(thin, np.nanmean(pooled, 1), mean)
    return q, mean, n, nb_mean


def rows_at(wide, fips, place: pd.DataFrame, nb, through: int, h: int) -> pd.DataFrame:
    q, mean, n, nb_mean = history_at(wide, through, nb)
    j = int(np.where(YEARS == through)[0][0])
    y = wide[:, j + h] if j + h < len(YEARS) else np.full(len(fips), np.nan)
    return pd.DataFrame({'fips': fips, 'row': np.arange(len(fips)), 'target_year': through + h, 'h': h, 'lat': place.lat.to_numpy(), 'lon': place.lon.to_numpy(), 'region': place.region.to_numpy(),
                         'region_code': place.region.astype('category').cat.codes.to_numpy(), 'h10': q[:, 0], 'h50': q[:, 1], 'h90': q[:, 2], 'hmean': mean, 'n_through': n, 'nb_mean': nb_mean, 'y': y})


class FreezeQuantiles:
    """Boosted quantiles with a conformal step: the band is widened by the 80% quantile of max(q10 − y, y − q90) on the
    latest answer year in the training rows (boosted quantiles start too narrow)."""
    def __init__(self, alphas=ALPHAS, conformal=True):
        self.alphas = alphas; self.ms = {}; self.conformal = conformal; self.widen = 0.0

    def fit(self, train):
        import lightgbm as lgb
        last = train.target_year.max()
        fit_rows = train[train.target_year < last] if self.conformal else train
        for a in self.alphas:
            self.ms[a] = lgb.LGBMRegressor(objective='quantile', alpha=a, **PARAMS).fit(fit_rows[FEATURES], fit_rows.y)
        if self.conformal:
            cal = train[train.target_year == last]
            q = self._raw(cal)
            self.widen = float(np.quantile(np.maximum(q[:, 0] - cal.y, cal.y - q[:, 2]), 0.8))
        return self

    def _raw(self, test):
        return np.sort(np.stack([self.ms[a].predict(test[FEATURES]) for a in self.alphas], 1), 1)  # q10 ≤ q50 ≤ q90

    def predict(self, test):
        q = self._raw(test)
        q[:, 0] -= self.widen; q[:, 2] += self.widen
        return q


def shifted_quantiles(wide: np.ndarray, reg: np.ndarray, test: pd.DataFrame, through: int, h: int, k: float) -> np.ndarray:
    """The county's flat quantiles moved by (trend at through+h − history mean); slope shrunk toward the region's, w = n/(n+k)."""
    level, slope, n, mean = T.ols(wide, YEARS, through)
    slope = T.shrink(slope, n, reg, k)
    rows = test.row.to_numpy()
    drift = (level + slope * h - mean)[rows]
    drift = np.where(np.isfinite(drift), drift, 0.0)
    return baseline_quantiles(test) + drift[:, None]


def baseline_quantiles(test: pd.DataFrame) -> np.ndarray:
    return test[['h10', 'h50', 'h90']].to_numpy(float)
