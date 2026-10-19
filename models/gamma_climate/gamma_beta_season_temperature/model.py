"""Gamma Beta (C1): season temperature 1–3 seasons ahead, per county and crop window.

Continuous targets (season mean temperature, GDD): a per-county linear warming trend with the slope shrunk toward the
climate region's median slope, w = n/(n+k). Day counts (heat days, hot nights): a Poisson log-linear trend with the same
shrinkage. Baseline: the flat mean of every season through the origin.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import data as D, trend as T

CONTINUOUS = ['tavg_c', 'gdd']
COUNTS = ['extreme_heat_days', 'hot_nights']
TARGETS = CONTINUOUS + COUNTS
YEARS = np.array(D.YEARS)


def table(crop: str, season: pd.DataFrame, S: pd.DataFrame, target: str):
    """Wide [county × year] for one crop window and target, plus the counties' climate regions."""
    s = season[season.crop.eq(crop)][['fips', 'year', target]]
    wide, fips = T.wide_table(s, target, D.YEARS)
    reg = pd.Series(S.set_index('fips').region).reindex(fips).to_numpy()
    return wide, fips, reg


def predict_trend(wide, reg, through: int, h: int, k: float, kind: str):
    """Trend prediction for year through+h and the flat-mean baseline, for every row."""
    if kind == 'poisson':
        a, b, n = T.poisson(wide, YEARS, through)
        b = T.shrink(b, n, reg, k)
        pred = np.exp(a + b * h)
    else:
        level, slope, n, _ = T.ols(wide, YEARS, through)
        slope = T.shrink(slope, n, reg, k)
        pred = level + slope * h
    m = (YEARS <= through)[None, :] & np.isfinite(wide)
    with np.errstate(invalid='ignore'):
        base = np.where(m, wide, 0).sum(1) / m.sum(1)
    pred = np.where(np.isfinite(pred), pred, base)
    return pred, base, n


def backtest(wide, reg, h: int, k: float, kind: str, test_years=D.TEST_YEARS) -> pd.DataFrame:
    parts = []
    for Y in test_years:
        j = int(np.where(YEARS == Y)[0][0])
        pred, base, n = predict_trend(wide, reg, Y - h, h, k, kind)
        y = wide[:, j]
        ok = np.isfinite(y) & np.isfinite(base)
        parts.append(pd.DataFrame({'row': np.where(ok)[0], 'target_year': Y, 'y': y[ok], 'pred': pred[ok], 'base': base[ok], 'n': n[ok]}))
    return pd.concat(parts, ignore_index=True)
