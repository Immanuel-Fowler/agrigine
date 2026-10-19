"""Beta Beta (L1): planted acres next season. Target is log(acres[T+h] / acres[T]), scale-free across counties.

Candidates: persistence (last value, the baseline), ridge regression on log changes, and a LightGBM challenger.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from models.common import data as D

FEATURES = ['dlog1', 'dlog2', 'crop_mix', 'state_dlog1', 'anom_t0', 'harvest_ratio', 'irrigated_share', 'dsci_t0', 'log_acres', 'region_code', 'h']
PARAMS = dict(num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, subsample=0.8, subsample_freq=1, verbose=-1, random_state=0, n_jobs=8)


def rows_for(crop: str, U: pd.DataFrame, L: pd.DataFrame, S: pd.DataFrame, season: pd.DataFrame, horizon: int) -> pd.DataFrame:
    u = U[U.crop.eq(crop)][['fips', 'year', 'acres_planted', 'harvest_ratio', 'irrigated_share', 'crop_mix']].copy()
    u = u[u.acres_planted > 0].sort_values(['fips', 'year'])
    wide = u.pivot_table(index='fips', columns='year', values='acres_planted').reindex(columns=D.YEARS)
    la = np.log(wide)
    g = la.stack(dropna=False).rename('log_acres').reset_index().rename(columns={'level_1': 'year'})
    g['year'] = g.year.astype(int)
    g = g.merge(u, on=['fips', 'year'], how='left')
    g = g.sort_values(['fips', 'year'])
    g['dlog1'] = g.groupby('fips').log_acres.diff(1)
    g['dlog2'] = g.groupby('fips').log_acres.diff(2)
    st = dict(zip(D.counties().fips, D.counties().state)); g['state'] = g.fips.map(st)
    state_tot = u.merge(pd.Series(st, name='state').rename_axis('fips').reset_index(), on='fips').groupby(['state', 'year']).acres_planted.sum().rename('state_acres').reset_index()
    state_tot['state_dlog1'] = np.log(state_tot.state_acres).groupby(state_tot.state).diff(1)
    g = g.merge(state_tot[['state', 'year', 'state_dlog1']], on=['state', 'year'], how='left')
    ss = season[season.crop.eq(crop)][['fips', 'year', 'yield_anomaly_pct', 'mean_dsci']].rename(columns={'yield_anomaly_pct': 'anom_t0', 'mean_dsci': 'dsci_t0'})
    g = g.merge(ss, on=['fips', 'year'], how='left')
    g = g.merge(S[['fips', 'region']], on='fips', how='left'); g['region_code'] = g.region.astype('category').cat.codes
    g['h'] = horizon
    g['target_year'] = g.year + horizon
    fut = g[['fips', 'year', 'log_acres']].assign(year=lambda d: d.year - horizon).rename(columns={'log_acres': 'log_future'})
    g = g.merge(fut, on=['fips', 'year'], how='left')
    g['y'] = g.log_future - g.log_acres
    g['crop'] = crop
    return g[g.log_acres.notna()]


class PlantedAcres:
    def __init__(self, variant='ridge'):
        self.variant = variant
        self.m = None
        self.med = None

    def fit(self, train, horizon):
        X = train[FEATURES]; y = train.y
        if self.variant == 'ridge':
            self.med = X.median()
            self.m = Ridge(alpha=1.0).fit(X.fillna(self.med), y)
        else:
            import lightgbm as lgb
            self.m = lgb.LGBMRegressor(objective='l1', **PARAMS).fit(X, y)
        return self

    def predict(self, test, horizon):
        X = test[FEATURES]
        d = self.m.predict(X.fillna(self.med)) if self.variant == 'ridge' else self.m.predict(X)
        return d


def baseline_last(train, test):
    """Persistence: no change in log acres."""
    return np.zeros(len(test))
