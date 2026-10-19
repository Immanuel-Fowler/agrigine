"""Gamma Gamma (C2): season rainfall as a distribution (p10, p50, p90) per county and crop window.

The served answer is the county's own empirical quantiles, pooled with its k nearest counties when the county's record is
thin. A LightGBM quantile challenger is backtested so its (expected ≈ 0) skill is on the record.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors

from models.common import data as D

ALPHAS = (0.1, 0.5, 0.9)
K_NEIGHBORS = 4
THIN = 20
YEARS = np.array(D.YEARS)
PARAMS = dict(num_leaves=15, min_data_in_leaf=200, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, verbose=-1, random_state=0, n_jobs=8)
FEATURES = ['lat', 'lon', 'region_code', 'mean_through', 'sd_through', 'last1', 'last3', 'target_year']


def neighbors(S: pd.DataFrame, fips: np.ndarray, k: int = K_NEIGHBORS) -> np.ndarray:
    """[row × k] indices of the nearest other counties (by lat/lon) among `fips`."""
    pts = S.set_index('fips').reindex(fips)[['lat', 'lon']].to_numpy()
    nn = NearestNeighbors(n_neighbors=k + 1).fit(pts)
    return nn.kneighbors(pts, return_distance=False)[:, 1:]


def quantiles_through(wide: np.ndarray, through: int, nb: np.ndarray | None, alphas=ALPHAS):
    """Empirical quantiles per row of the seasons ≤ through. With `nb`, rows with under THIN seasons pool their neighbors'."""
    m = (YEARS <= through)[None, :] & np.isfinite(wide)
    v = np.where(m, wide, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        own = np.nanquantile(v, alphas, axis=1).T  # [row × alphas]
    n = m.sum(1)
    if nb is None:
        return own, n
    pooled = np.concatenate([v] + [v[nb[:, j]] for j in range(nb.shape[1])], axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        pq = np.nanquantile(pooled, alphas, axis=1).T
    thin = (n < THIN)[:, None]
    return np.where(thin, pq, own), n


def challenger_rows(wide, fips, S, through: int, h: int) -> pd.DataFrame:
    """Features known at `through` for every county; y is the season at through+h when known."""
    m = (YEARS <= through)[None, :] & np.isfinite(wide); v = np.where(m, wide, np.nan)
    with np.errstate(invalid='ignore'):
        mean = np.nanmean(v, 1); sd = np.nanstd(v, 1)
    j = int(np.where(YEARS == through)[0][0])
    last1 = wide[:, j]; last3 = np.nanmean(wide[:, max(0, j - 2):j + 1], 1)
    y = wide[:, j + h] if j + h < len(YEARS) else np.full(len(fips), np.nan)
    place = S.set_index('fips').reindex(fips)
    return pd.DataFrame({'fips': fips, 'lat': place.lat.to_numpy(), 'lon': place.lon.to_numpy(), 'region': place.region.to_numpy(),
                         'region_code': place.region.astype('category').cat.codes.to_numpy(), 'mean_through': mean, 'sd_through': sd,
                         'last1': last1, 'last3': last3, 'target_year': through + h, 'y': y})


class RainQuantiles:
    """Boosted quantiles, conformally widened on the latest answer year in the training rows (boosted quantiles start too narrow)."""
    def __init__(self, alphas=ALPHAS):
        self.alphas = alphas; self.ms = {}; self.widen = 0.0

    def fit(self, train):
        import lightgbm as lgb
        last = train.target_year.max(); fit_rows = train[train.target_year < last]; cal = train[train.target_year == last]
        for a in self.alphas:
            self.ms[a] = lgb.LGBMRegressor(objective='quantile', alpha=a, **PARAMS).fit(fit_rows[FEATURES], fit_rows.y)
        q = self._raw(cal)
        self.widen = float(np.quantile(np.maximum(q[:, 0] - cal.y, cal.y - q[:, 2]), 0.8))
        return self

    def _raw(self, test):
        return np.sort(np.stack([self.ms[a].predict(test[FEATURES]) for a in self.alphas], 1), 1)

    def predict(self, test):
        q = self._raw(test); q[:, 0] -= self.widen; q[:, 2] += self.widen
        return np.maximum(q, 0)
