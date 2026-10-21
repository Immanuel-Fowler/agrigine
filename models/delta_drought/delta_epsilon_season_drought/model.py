"""Delta Epsilon (D4): next season's drought summary for a county and crop window, from where the year ended: weeks in
D2+ (LightGBM Poisson), the season's mean DSCI (L2) and the worst level (an ordinal: stacked binaries P(level ≥ j),
expected level = Σ P(level ≥ j)). Features at the origin: the ending year's season summary and the county's typical
season through it, the DSCI on the last map of the year, the soil moisture on Dec 31 and its county mean, the soil,
the crop and the region. Baselines: the county's typical season (expanding means) and its modal worst level.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D

FEATURES = ['wk_t0', 'dsci_t0', 'sv_t0', 'typ_wk', 'typ_dsci', 'typ_sv', 'dsci_end', 'soil_end', 'soil_end_mean', 'aws_100cm_mm', 'droughty_pct', 'crop_code', 'region_code']
PARAMS = dict(num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, random_state=0, n_jobs=8)
LEVELS = [1, 2, 3, 4, 5]


def table() -> pd.DataFrame:
    s = D.season()[['fips', 'crop', 'year', 'weeks_in_d2_plus', 'mean_dsci', 'max_drought_severity']].rename(columns={'weeks_in_d2_plus': 'wk_t0', 'mean_dsci': 'dsci_t0', 'max_drought_severity': 'sv_t0'}).sort_values(['fips', 'crop', 'year'])
    g = s.groupby(['fips', 'crop'])
    s['typ_wk'] = g.wk_t0.transform(lambda x: x.expanding().mean()); s['typ_dsci'] = g.dsci_t0.transform(lambda x: x.expanding().mean()); s['typ_sv'] = g.sv_t0.transform(lambda x: x.expanding().mean())
    s['typ_sv_mode'] = g.sv_t0.transform(lambda x: x.expanding().apply(lambda v: pd.Series(v).mode().iloc[0] if len(v) else np.nan, raw=False))
    # The year's end: the DSCI on the last map and the soil moisture on Dec 31, with the county's Dec 31 mean through the origin.
    dsci, _ = B.drought_daily(); soil = D.daily('soil_wetness_pct'); pos = D.order(); fips = np.array(list(pos))
    ends = {y: D.day_index(pd.Timestamp(y, 12, 31)) for y in D.YEARS}
    e = pd.DataFrame({'year': np.repeat(list(ends), len(fips)), 'fips': np.tile(fips, len(ends)),
                      'dsci_end': np.concatenate([np.asarray(dsci[i]) for i in ends.values()]), 'soil_end': np.concatenate([np.asarray(soil[i]) for i in ends.values()])})
    e = e.sort_values(['fips', 'year']); e['soil_end_mean'] = e.groupby('fips').soil_end.transform(lambda x: x.expanding().mean())
    s = s.merge(e, on=['fips', 'year'], how='left')
    S = B.place()[['fips', 'region', 'aws_100cm_mm', 'droughty_pct']]; s = s.merge(S, on='fips', how='left')
    s['crop_code'] = s.crop.map({c: j for j, c in enumerate(D.CROPS)}); s['region_code'] = s.region.astype('category').cat.codes
    nxt = s[['fips', 'crop', 'year', 'wk_t0', 'dsci_t0', 'sv_t0']].assign(year=lambda d: d.year - 1).rename(columns={'wk_t0': 'y_wk', 'dsci_t0': 'y_dsci', 'sv_t0': 'y_sv'})
    s = s.merge(nxt, on=['fips', 'crop', 'year'], how='left'); s['target_year'] = s.year + 1
    return s


class SeasonDrought:
    def fit(self, train: pd.DataFrame):
        import lightgbm as lgb
        tr = train[train.y_wk.notna()]
        self.wk = lgb.LGBMRegressor(objective='poisson', **PARAMS).fit(tr[FEATURES], tr.y_wk)
        self.dsci = lgb.LGBMRegressor(objective='l2', **PARAMS).fit(tr[FEATURES], tr.y_dsci)
        self.sv = {j: lgb.LGBMClassifier(**PARAMS).fit(tr[FEATURES], (tr.y_sv >= j).astype(int)) if (tr.y_sv >= j).nunique() > 1 else None for j in LEVELS}
        return self

    def predict(self, test: pd.DataFrame):
        p = {j: (self.sv[j].predict_proba(test[FEATURES])[:, 1] if self.sv[j] is not None else np.zeros(len(test))) for j in LEVELS}
        # Stacked binaries made monotone: P(≥ j) cannot exceed P(≥ j−1).
        for j in LEVELS[1:]:
            p[j] = np.minimum(p[j], p[j - 1])
        return {'wk': self.wk.predict(test[FEATURES]), 'dsci': self.dsci.predict(test[FEATURES]), 'sv_expected': sum(p[j] for j in LEVELS), 'p_d2': p[3]}
