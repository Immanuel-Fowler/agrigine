"""Zeta Beta (R1): crop-insurance loss risk by cause, one season ahead. For each county, crop and cause group, the chance
of any payout next season and the expected payout per planted acre.

Two-stage LightGBM per cause group: a binary classifier for "any payout", a Gamma regressor for the dollars per planted
acre where there was one; expected loss = p × amount. Features at the origin year T (for the season T+1): the county's
payout history for the cause (10-year mean $/acre, share of years paid, last year's $/acre, policies indemnified last
year), its planted acres and irrigated share, its soil (AWS, drought-prone share, NCCPI), its typical season (mean DSCI,
weeks in D2+, heat days through T), its yield volatility (the L block), the crop and the climate region. Baseline: the
10-year mean payout per acre for the cause. Price decline is a market effect and is kept as its own group, scored but
labeled.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D

GROUPS = ['drought', 'heat', 'wet', 'hail', 'wind', 'freeze', 'price', 'other']
HIST = 10
FEATURES = ['hist_mean', 'hist_share', 'last_amt', 'last_policies', 'log_acres', 'irrigated_share', 'aws_100cm_mm', 'droughty_pct', 'nccpi', 'typ_dsci', 'typ_d2_weeks', 'typ_heat', 'volatility', 'crop_code', 'region_code']
PARAMS_BIN = dict(objective='binary', num_leaves=31, min_data_in_leaf=100, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, random_state=0, n_jobs=8)
PARAMS_AMT = dict(objective='gamma', num_leaves=15, min_data_in_leaf=100, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, random_state=0, n_jobs=8)
NCCPI_COL = {'corn': 'nccpi_corn', 'soybeans': 'nccpi_soy', 'wheat': 'nccpi_sg', 'sorghum': 'nccpi_corn', 'cotton': 'nccpi_cotton', 'rice': 'nccpi_corn'}


def payouts() -> pd.DataFrame:
    """County × crop × year × cause group: indemnity USD and policies indemnified (0 where none)."""
    i = D.insurance(); i = i[i.year.isin(D.YEARS)]
    g = i.groupby(['fips', 'crop', 'year', 'cause_group']).agg(usd=('indemnity_usd', 'sum'), policies=('policies_indemnified', 'sum')).reset_index()
    return g


def table() -> pd.DataFrame:
    """One row per county × crop × year (with planted acres) × cause group, with the features at T and the answer at T+1."""
    U = B.land_use(); L = B.history(); S = B.place(); season = D.season()
    base = U[U.acres_planted > 0][['fips', 'crop', 'year', 'acres_planted', 'irrigated_share']].copy()
    pay = payouts()
    rows = []
    for grp in GROUPS:
        p = pay[pay.cause_group.eq(grp)][['fips', 'crop', 'year', 'usd', 'policies']]
        b = base.merge(p, on=['fips', 'crop', 'year'], how='left').fillna({'usd': 0.0, 'policies': 0.0})
        b['amt'] = b.usd / b.acres_planted
        b = b.sort_values(['fips', 'crop', 'year'])
        grpby = b.groupby(['fips', 'crop'])
        # History through T (inclusive): the trailing 10-year mean $/acre and share of years paid; last year's values are T's own.
        b['hist_mean'] = grpby.amt.transform(lambda s: s.rolling(HIST, min_periods=1).mean())
        b['hist_share'] = grpby.amt.transform(lambda s: (s > 0).astype(float).rolling(HIST, min_periods=1).mean())
        b['last_amt'] = b.amt; b['last_policies'] = b.policies
        # The answer: next year's payout for the same county, crop and cause.
        nxt = b[['fips', 'crop', 'year', 'amt', 'usd', 'acres_planted']].assign(year=lambda d: d.year - 1).rename(columns={'amt': 'y_amt', 'usd': 'y_usd', 'acres_planted': 'y_acres'})
        b = b.merge(nxt, on=['fips', 'crop', 'year'], how='left')
        b['cause'] = grp
        rows.append(b)
    t = pd.concat(rows, ignore_index=True)
    t['log_acres'] = np.log(t.acres_planted)
    # Typical season through T (expanding means of the season table) and the county's yield volatility.
    s = season[['fips', 'crop', 'year', 'mean_dsci', 'weeks_in_d2_plus', 'extreme_heat_days']].sort_values(['fips', 'crop', 'year'])
    g = s.groupby(['fips', 'crop'])
    s['typ_dsci'] = g.mean_dsci.transform(lambda x: x.expanding().mean()); s['typ_d2_weeks'] = g.weeks_in_d2_plus.transform(lambda x: x.expanding().mean()); s['typ_heat'] = g.extreme_heat_days.transform(lambda x: x.expanding().mean())
    t = t.merge(s[['fips', 'crop', 'year', 'typ_dsci', 'typ_d2_weeks', 'typ_heat']], on=['fips', 'crop', 'year'], how='left')
    t = t.merge(L[['fips', 'crop', 'year', 'volatility']], on=['fips', 'crop', 'year'], how='left')
    soil = S[['fips', 'region', 'aws_100cm_mm', 'droughty_pct', 'nccpi_corn', 'nccpi_soy', 'nccpi_sg', 'nccpi_cotton']]
    t = t.merge(soil, on='fips', how='left')
    t['nccpi'] = [row[NCCPI_COL[c]] for c, row in zip(t.crop, t[['nccpi_corn', 'nccpi_soy', 'nccpi_sg', 'nccpi_cotton']].to_dict('records'))]
    t['crop_code'] = t.crop.map({c: j for j, c in enumerate(D.CROPS)}); t['region_code'] = t.region.astype('category').cat.codes
    t['target_year'] = t.year + 1
    return t


class LossRisk:
    def __init__(self):
        self.clf = None; self.amt = None; self.mean_amt = 0.0

    def fit(self, train: pd.DataFrame):
        import lightgbm as lgb
        tr = train[train.y_amt.notna()]
        self.clf = lgb.LGBMClassifier(**PARAMS_BIN).fit(tr[FEATURES], (tr.y_amt > 0).astype(int))
        pos = tr[tr.y_amt > 0]
        self.mean_amt = float(pos.y_amt.mean()) if len(pos) else 0.0
        self.amt = lgb.LGBMRegressor(**PARAMS_AMT).fit(pos[FEATURES], pos.y_amt) if len(pos) >= 200 else None
        return self

    def predict(self, test: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """(chance of any payout, expected $ per planted acre)."""
        p = self.clf.predict_proba(test[FEATURES])[:, 1]
        a = self.amt.predict(test[FEATURES]) if self.amt is not None else np.full(len(test), self.mean_amt)
        return p, p * np.maximum(a, 0)
