"""Delta Beta (D1): the chance that a county is in severe drought (D2+) at any point in the next 4 or 8 weeks.

LightGBM binary classifier on the drought state of the day (the map in effect, its 28-day change, 30-day rain, water
balance, soil moisture, high temperature and air dryness with their departures from normal), the day of year, and the
place (soil water, drought-prone share, climate region, latitude). Probabilities are calibrated by isotonic regression
on the year before the test year, which the model never trained on. Baselines: the county's usual rate for the calendar
month (from training years only), and "same as now".
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from models.common import blocks as B, data as D

HORIZONS = {'4w': 28, '8w': 56}
STATIC = ['aws_100cm_mm', 'droughty_pct', 'region_code', 'lat']
FEATURES = B.DROUGHT_FEATURES + ['doy_sin', 'doy_cos'] + STATIC
PARAMS = dict(num_leaves=31, min_data_in_leaf=200, learning_rate=0.08, n_estimators=250, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9,
              verbose=-1, random_state=0, n_jobs=8)
YEARS_OF_DAY = D.DATES.year.to_numpy()
MONTH_OF_DAY = D.DATES.month.to_numpy()
DOY = D.DATES.dayofyear.to_numpy()


def statics() -> np.ndarray:
    """[county][STATIC] float32 in county order."""
    S = B.place().set_index('fips').reindex(list(D.order()))
    S['region_code'] = S.region.astype('category').cat.codes
    return S[STATIC].to_numpy(np.float32)


def rows(days: np.ndarray, cube: np.ndarray, label: np.ndarray, S: np.ndarray) -> pd.DataFrame:
    """Every county on the given days: features, the label, the day and county indexes."""
    n_c = cube.shape[2]
    X = {f: cube[j][days].astype(np.float32).reshape(-1) for j, f in enumerate(B.DROUGHT_FEATURES)}
    ang = 2 * np.pi * DOY[days] / 365.25
    X['doy_sin'] = np.repeat(np.sin(ang).astype(np.float32), n_c); X['doy_cos'] = np.repeat(np.cos(ang).astype(np.float32), n_c)
    for j, f in enumerate(STATIC):
        X[f] = np.tile(S[:, j], len(days))
    df = pd.DataFrame(X)
    df['y'] = np.asarray(label)[days].astype(np.float32).reshape(-1)
    df['day'] = np.repeat(days, n_c); df['county'] = np.tile(np.arange(n_c), len(days))
    return df


class DroughtChance:
    def __init__(self):
        self.m = None; self.cal = None

    def fit(self, train: pd.DataFrame, calib: pd.DataFrame | None = None):
        import lightgbm as lgb
        tr = train[train.y.notna()]
        self.m = lgb.LGBMClassifier(**PARAMS).fit(tr[FEATURES], tr.y.astype(int))
        if calib is not None:
            c = calib[calib.y.notna()]
            self.cal = IsotonicRegression(y_min=0, y_max=1, out_of_bounds='clip').fit(self.m.predict_proba(c[FEATURES])[:, 1], c.y)
        return self

    def predict_raw(self, test: pd.DataFrame) -> np.ndarray:
        return self.m.predict_proba(test[FEATURES])[:, 1]

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        raw = self.predict_raw(test)
        return self.cal.predict(raw) if self.cal is not None else raw


def usual_rate(label: np.ndarray, years_mask: np.ndarray) -> np.ndarray:
    """[month 1..12][county] mean label over the days of the given years: the county's usual rate for the calendar month."""
    out = np.full((13, label.shape[1]), np.nan, np.float32)
    lab = np.asarray(label)
    for m in range(1, 13):
        sel = years_mask & (MONTH_OF_DAY == m)
        out[m] = np.nanmean(lab[sel], axis=0)
    return out


def train_days(exclude_years: set[int], horizon: int, first_day: int = 17, step: int = 7) -> np.ndarray:
    """Every `step`-th day whose label window [d+1, d+horizon] touches none of the excluded years and stays in the record."""
    days = np.arange(first_day, len(D.DATES) - horizon, step)
    ok = np.ones(len(days), bool)
    for y in exclude_years:
        a = int(np.where(YEARS_OF_DAY == y)[0][0]); b = int(np.where(YEARS_OF_DAY == y)[0][-1])
        ok &= (days + horizon < a) | (days > b)
    return days[ok]
