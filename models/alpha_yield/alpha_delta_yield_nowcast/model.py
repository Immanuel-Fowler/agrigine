"""Alpha Delta (Y3): the season's final yield, as % above or below the county's trailing trend, predicted on any day of
the season from the weather, water and drought so far.

LightGBM (Huber loss, robust like L1) on the season cube (season-to-date rain, GDD, heat, hot nights, flowering heat, 30-day temperature, rain,
water balance and air dryness departures, soil moisture, drought now and to date) plus the place (soil water,
drought-prone share, NCCPI, climate region) and the irrigated share, with monotone constraints so more heat, dryness or
drought can only lower the prediction. Centered on the training seasons' mean anomaly so an ordinary season predicts the
trend (0%). Baseline: the trend alone (0%). Shared row builder for Alpha Epsilon.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.alpha_yield.alpha_gamma_yield_range.model import NCCPI_COL
from models.common import blocks as B, data as D

STATIC = ['aws_100cm_mm', 'droughty_pct', 'nccpi', 'region_code']
FEATURES = B.CUBE_FEATURES + STATIC + ['irrigated_share']
# −1: the feature can only lower the predicted anomaly.
MONOTONE = {'heat_std': -1, 'hotnight_std': -1, 'flower_heat': -1, 'tmax30_anom': -1, 'vpd30': -1, 'dsci_now': -1, 'dsci_std': -1, 'd2_weeks_std': -1}
# Huber rather than L1: LightGBM cannot combine monotone constraints with the L1 objective; delta = 10 points keeps the robustness.
PARAMS = dict(objective='huber', alpha=10.0, num_leaves=15, min_data_in_leaf=200, learning_rate=0.05, n_estimators=300, reg_lambda=2.0, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.9, verbose=-1, random_state=0, n_jobs=8)
LOSS_PCT = -10.0          # a loss: the final yield at least 10% under the trend
# The inspection date per crop: the day the watch list is judged on (wheat harvests in June, so May 1).
INSPECTION = {'corn': (8, 1), 'soybeans': (8, 1), 'sorghum': (8, 1), 'cotton': (8, 1), 'rice': (8, 1), 'wheat': (5, 1)}
TRAIN_STEP = 7


def season_table(crop: str) -> pd.DataFrame:
    """County × season: the expected yield (the trailing trend known the year before, Alpha Beta's h = 1 line), the
    reported yield and its anomaly %, the loss flag, the previous year's irrigated share."""
    L = B.history(); U = B.land_use(); S = B.place()
    g = L[L.crop.eq(crop)][['fips', 'year', 'y_t0', 'trend_level', 'trend_slope', 'mean_through', 'state_slope']].copy()
    prev = g[['fips', 'year', 'trend_level', 'trend_slope', 'mean_through', 'state_slope']].assign(year=lambda d: d.year + 1) \
        .rename(columns={'trend_level': 'l', 'trend_slope': 's', 'mean_through': 'm', 'state_slope': 'ss'})
    t = g[['fips', 'year', 'y_t0']].merge(prev, on=['fips', 'year'], how='left')
    exp = np.where(np.isfinite(t.l), t.l + t.s, t.m + t.ss.fillna(0))
    t['expected'] = np.where(exp > 0, exp, np.nan)
    t['anomaly'] = (t.y_t0 / t.expected - 1) * 100
    t['loss'] = np.where(t.anomaly.notna(), (t.anomaly <= LOSS_PCT).astype(float), np.nan)
    u = U[U.crop.eq(crop)][['fips', 'year', 'irrigated_share']].assign(year=lambda d: d.year + 1)
    t = t.merge(u, on=['fips', 'year'], how='left')
    s = S[['fips', 'region', 'aws_100cm_mm', 'droughty_pct', NCCPI_COL[crop]]].rename(columns={NCCPI_COL[crop]: 'nccpi'})
    s['region_code'] = s.region.astype('category').cat.codes
    return t.merge(s, on='fips', how='left')


class SeasonRows:
    """Builds feature rows for a crop from its cube: every county on the chosen seasons and days of season."""
    def __init__(self, crop: str):
        self.crop = crop
        self.cube, self.days = B.season_cube(crop)
        _, self.d2 = B.drought_daily()      # [day][county] D2+ flag, for the drought list on any day
        self.n_days = self.cube.shape[2]
        pos = D.order()
        t = season_table(crop)
        n_c = len(pos); n_s = len(D.YEARS)
        self.expected = np.full((n_s, n_c), np.nan, np.float32); self.anomaly = np.full((n_s, n_c), np.nan, np.float32)
        self.loss = np.full((n_s, n_c), np.nan, np.float32); self.irr = np.full((n_s, n_c), np.nan, np.float32)
        si = (t.year.to_numpy() - D.YEARS[0]); ci = t.fips.map(pos).to_numpy()
        ok = np.isfinite(ci); si, ci = si[ok], ci[ok].astype(int)
        self.expected[si, ci] = t.expected.to_numpy()[ok]; self.anomaly[si, ci] = t.anomaly.to_numpy()[ok]
        self.loss[si, ci] = t.loss.to_numpy()[ok]; self.irr[si, ci] = t.irrigated_share.to_numpy()[ok]
        self.static = np.full((n_c, len(STATIC)), np.nan, np.float32)
        st = t.drop_duplicates('fips'); cj = st.fips.map(pos).to_numpy(); okj = np.isfinite(cj)
        self.static[cj[okj].astype(int)] = st[STATIC].to_numpy(np.float32)[okj]
        self.has_target = np.isfinite(self.anomaly)

    def season_length(self, season_idx: int) -> int:
        return int((self.days[season_idx] >= 0).sum())

    def rows(self, seasons: list[int], days: np.ndarray, with_target_only: bool = True) -> pd.DataFrame:
        """Rows for the season indexes × days of season (0-based) × counties; `y` is the final anomaly, `loss` the flag."""
        X, s_idx, d_idx, c_idx = B.cube_rows(self.cube, seasons, days)
        for j, f in enumerate(STATIC):
            X[f] = self.static[c_idx, j]
        X['irrigated_share'] = self.irr[s_idx, c_idx]
        abs_day = self.days[s_idx, d_idx]
        X['d2_now'] = np.where(abs_day >= 0, np.asarray(self.d2)[np.maximum(abs_day, 0), c_idx], np.nan)
        X['y'] = self.anomaly[s_idx, c_idx]; X['loss'] = self.loss[s_idx, c_idx]; X['expected'] = self.expected[s_idx, c_idx]
        X['season'] = s_idx; X['dos'] = d_idx; X['county'] = c_idx
        # Past the season's end the cube is NaN: drop those rows (seasons differ in length only for leap years).
        X = X[np.isfinite(X.frac.to_numpy())]
        return X[np.isfinite(X.y.to_numpy())] if with_target_only else X

    def train_days(self) -> np.ndarray:
        return np.arange(TRAIN_STEP - 1, self.n_days, TRAIN_STEP)

    def day_of_season(self, season_idx: int, month: int, day: int) -> int | None:
        """The 0-based day of season of a calendar date in that season, or None if outside it."""
        y = D.YEARS[season_idx]
        a, b = D.season_days(self.crop, y)
        d = D.day_index(pd.Timestamp(y, month, day))
        return d - a if a <= d <= b else None


class YieldNowcast:
    def __init__(self, centering: bool = True):
        self.m = None; self.center = 0.0; self.centering = centering

    def fit(self, train: pd.DataFrame):
        import lightgbm as lgb
        # Centering: fit on y − mean(y_train) and do not add it back, so an ordinary season predicts the trend (0%). It also
        # shifts every prediction by −mean, which is a bias when the training seasons ran above their trailing trends.
        self.center = float(train.y.mean()) if self.centering else 0.0
        mono = [MONOTONE.get(f, 0) for f in FEATURES]
        self.m = lgb.LGBMRegressor(monotone_constraints=mono, **PARAMS).fit(train[FEATURES], train.y - self.center)
        return self

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        # Not re-centered: an ordinary season predicts the trend (0%), not the training years' average surprise.
        return self.m.predict(test[FEATURES])
