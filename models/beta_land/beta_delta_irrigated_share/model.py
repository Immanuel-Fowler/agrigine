"""Beta Delta (L3): the irrigated share of a county's crop next season. Last value plus the state's drift, and a ridge
line on the county's last two shares, the state's change and the soil, against the last value alone. The share feeds
Alpha Gamma and Alpha Delta; it moves slowly, so the question is whether anything beats persistence.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from models.common import blocks as B, data as D

FEATURES = ['share_t0', 'share_t1', 'state_drift', 'droughty_pct', 'aws_100cm_mm', 'h']


def rows_for(crop: str, horizon: int) -> pd.DataFrame:
    U = B.land_use(); S = B.place()
    u = U[U.crop.eq(crop) & U.irrigated_share.notna()][['fips', 'year', 'irrigated_share']].sort_values(['fips', 'year'])
    wide = u.pivot_table(index='fips', columns='year', values='irrigated_share').reindex(columns=D.YEARS)
    g = wide.stack(dropna=False).rename('share_t0').reset_index().rename(columns={'level_1': 'year'}); g['year'] = g.year.astype(int)
    g = g.sort_values(['fips', 'year']); g['share_t1'] = g.groupby('fips').share_t0.shift(1)
    st = dict(zip(D.counties().fips, D.counties().state)); g['state'] = g.fips.map(st)
    sm = g.groupby(['state', 'year']).share_t0.mean().rename('state_mean').reset_index(); sm['state_drift'] = sm.groupby('state').state_mean.diff()
    g = g.merge(sm[['state', 'year', 'state_drift']], on=['state', 'year'], how='left')
    g = g.merge(S[['fips', 'region', 'droughty_pct', 'aws_100cm_mm']], on='fips', how='left')
    g['h'] = horizon; g['target_year'] = g.year + horizon; g['crop'] = crop
    fut = g[['fips', 'year', 'share_t0']].assign(year=lambda d: d.year - horizon).rename(columns={'share_t0': 'y'})
    g = g.merge(fut, on=['fips', 'year'], how='left')
    return g[g.share_t0.notna()]


class IrrigatedShare:
    def __init__(self, variant='drift'):
        self.variant = variant; self.m = None; self.med = None

    def fit(self, train, horizon):
        if self.variant == 'ridge':
            tr = train[train.y.notna()]
            if len(tr) < 10:
                self.variant = 'drift'       # too thin for a line: the drift serves
                return self
            X = tr[FEATURES]; self.med = X.median(); self.m = Ridge(alpha=1.0).fit(X.fillna(self.med), tr.y)
        return self

    def predict(self, test, horizon):
        if self.variant == 'ridge':
            return np.clip(self.m.predict(test[FEATURES].fillna(self.med)), 0, 1)
        # last value plus the state's last change, carried h years
        return np.clip(test.share_t0 + test.state_drift.fillna(0) * horizon, 0, 1).to_numpy()


def baseline_last(train, test):
    return test.share_t0.to_numpy()
