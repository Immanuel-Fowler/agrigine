"""Alpha Epsilon (Y4): the chance, on any day of the season, that the county's final yield ends at least 10% under its
trend. LightGBM binary on the same season rows as Alpha Delta, with scale_pos_weight for the ~12% positive rate and
isotonic calibration on the year before the test year. Baseline: the D2+ list on the same day (1 if the county is in
severe drought, else 0) and, for context, the training seasons' loss rate.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from models.alpha_yield.alpha_delta_yield_nowcast.model import FEATURES as CUBE_FEATURES, MONOTONE as CUBE_MONOTONE, SeasonRows
from models.common import data as D

# Beyond the season cube: the drought map in effect, the 4- and 8-week drought chance (Delta Beta) and the yield nowcast
# (Alpha Delta) for the same day, read from those models' leave-one-year-out files so nothing from the test year leaks.
SIGNALS = ['d2_now', 'drought_4w', 'drought_8w', 'nowcast']
FEATURES = CUBE_FEATURES + SIGNALS
MONOTONE = {**CUBE_MONOTONE, 'd2_now': -1, 'drought_4w': -1, 'drought_8w': -1, 'nowcast': +1}   # in the nowcast's sign: these lower the anomaly


def attach_signals(df: pd.DataFrame, sr: SeasonRows) -> pd.DataFrame:
    """Adds SIGNALS to season rows by their absolute day and county."""
    abs_day = sr.days[df.season.to_numpy(), df.dos.to_numpy()]; ci = df.county.to_numpy(); ok = abs_day >= 0; ad = np.maximum(abs_day, 0)
    out = df.copy()
    for name, path in (('drought_4w', D.OUT / 'delta_beta' / 'daily_4w.npy'), ('drought_8w', D.OUT / 'delta_beta' / 'daily_8w.npy'), ('nowcast', D.OUT / 'alpha_delta' / f'daily_yield_{sr.crop}.npy')):
        if path.exists():
            a = np.load(path, mmap_mode='r'); v = np.asarray(a[ad, ci], np.float32); out[name] = np.where(ok, v, np.nan)
        else:
            out[name] = np.nan
    return out

PARAMS = dict(num_leaves=15, min_data_in_leaf=200, learning_rate=0.05, n_estimators=300, reg_lambda=2.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9,
              verbose=-1, random_state=0, n_jobs=8)


class LossWarning:
    def __init__(self):
        self.m = None; self.cal = None

    def fit(self, train: pd.DataFrame, calib: pd.DataFrame | None = None):
        import lightgbm as lgb
        pos = float(train.loss.mean())
        spw = (1 - pos) / max(pos, 1e-3)
        # Monotone +1 here: more heat or drought can only raise the chance of a loss.
        mono = [-MONOTONE.get(f, 0) for f in FEATURES]
        self.m = lgb.LGBMClassifier(scale_pos_weight=spw, monotone_constraints=mono, **PARAMS).fit(train[FEATURES], train.loss.astype(int))
        if calib is not None and len(calib) and calib.loss.nunique() > 1:
            self.cal = IsotonicRegression(y_min=0, y_max=1, out_of_bounds='clip').fit(self.m.predict_proba(calib[FEATURES])[:, 1], calib.loss)
        return self

    def predict_raw(self, test: pd.DataFrame) -> np.ndarray:
        return self.m.predict_proba(test[FEATURES])[:, 1]

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        raw = self.predict_raw(test)
        return self.cal.predict(raw) if self.cal is not None else raw
