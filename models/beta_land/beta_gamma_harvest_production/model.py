"""Beta Gamma (L2): the harvest ratio (harvested / planted) at season end, and production = yield × harvested acres.

LightGBM on logit(ratio) from the season's drought and weather, irrigated share and the county's own mean ratio.
Production is never fitted: it is Alpha Beta's yield × Beta Beta's planted acres × this ratio.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import data as D

FEATURES = ['mean_dsci', 'weeks_in_d2_plus', 'extreme_heat_days', 'heavy_rain_days', 'precip_anomaly_pct', 'irrigated_share', 'ratio_mean', 'droughty_pct', 'region_code']
PARAMS = dict(num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, verbose=-1, random_state=0, n_jobs=8)
EPS = 0.01


def logit(p):
    p = np.clip(p, EPS, 1 - EPS); return np.log(p / (1 - p))


def expit(x):
    return 1 / (1 + np.exp(-x))


def rows_for(crop: str, U: pd.DataFrame, S: pd.DataFrame, season: pd.DataFrame) -> pd.DataFrame:
    """One row per county and season with the season's own weather (known at season end) and the ratio as the answer."""
    u = U[U.crop.eq(crop)][['fips', 'year', 'harvest_ratio', 'irrigated_share', 'acres_planted']].copy()
    u = u[u.acres_planted > 0].sort_values(['fips', 'year'])
    # The county's mean ratio through the previous season (no leakage).
    u['ratio_mean'] = u.groupby('fips').harvest_ratio.transform(lambda s: s.shift(1).expanding().mean())
    s = season[season.crop.eq(crop)][['fips', 'year', 'mean_dsci', 'weeks_in_d2_plus', 'extreme_heat_days', 'heavy_rain_days', 'precip_anomaly_pct']]
    g = u.merge(s, on=['fips', 'year'], how='left').merge(S[['fips', 'region', 'droughty_pct']], on='fips', how='left')
    g['region_code'] = g.region.astype('category').cat.codes
    g['y'] = logit(g.harvest_ratio)
    g['target_year'] = g.year; g['crop'] = crop
    return g


class HarvestRatio:
    def fit(self, train, horizon):
        import lightgbm as lgb
        self.m = lgb.LGBMRegressor(objective='l2', **PARAMS).fit(train[FEATURES], train.y)
        return self

    def predict(self, test, horizon):
        return self.m.predict(test[FEATURES])


def baseline_mean_ratio(train, test):
    return logit(test.ratio_mean.to_numpy(float))
