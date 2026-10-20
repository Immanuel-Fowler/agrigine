"""Delta Gamma (D2): the weekly Drought Monitor path past the records: DSCI k weeks ahead, k = 1..26, then a fade to
the county's week-of-year normal.

Rows: county × map week w × horizon k. Target: DSCI[w+k] − DSCI[w]. Features: DSCI now and 4, 8, 12 weeks ago; the
D-level shares now; the 30-day water balance and rain departures and the soil-moisture departure on the map date; week of
year; the county's normal DSCI at the target week minus now; k. One LightGBM per horizon bucket (1–4, 5–12, 13–26 weeks),
with k as a feature inside the bucket. Baselines: persistence (no change) and the county's week-of-year normal; the
measured fade (departure × r[k]) is the third candidate and what the hackathon served.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D
from models.delta_drought.delta_delta_soil_moisture.model import app_channels, normal_through

BUCKETS = [('1–4 weeks', 1, 4), ('5–12 weeks', 5, 12), ('13–26 weeks', 13, 26)]
FEATURES = ['dsci', 'dsci_l4', 'dsci_l8', 'dsci_l12', 'd0', 'd1', 'd2', 'd3', 'd4', 'wb30_anom', 'rain30_anom', 'soil_anom', 'woy_sin', 'woy_cos', 'normal_gap', 'normal_now', 'k']
PARAMS = dict(objective='l2', num_leaves=31, min_data_in_leaf=200, learning_rate=0.05, n_estimators=300, reg_lambda=1.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.9,
              verbose=-1, random_state=0, n_jobs=8)
WEEK_STRIDE = 2       # training origins every 2nd week
MAX_LAG_WEEKS = 160


def weekly() -> dict:
    """The weekly maps as arrays: weeks (dates), [week][county] DSCI and D0–D4 shares, and the week-of-year slot."""
    d = D.drought_weekly(); pos = D.order(); weeks = sorted(d.map_date.unique())
    def wide(col):
        return d.pivot_table(index='map_date', columns='fips', values=col).reindex(index=weeks, columns=list(pos)).to_numpy(np.float32)
    out = {'weeks': pd.to_datetime(pd.Index(weeks)), 'dsci': wide('dsci')}
    for j in range(5):
        out[f'd{j}'] = wide(f'D{j}')
    out['woy'] = out['weeks'].isocalendar().week.to_numpy().astype(int).clip(1, 52) - 1
    out['day_index'] = np.array([D.day_index(w) for w in out['weeks']])
    return out


def week_normal(dsci: np.ndarray, woy: np.ndarray, weeks: pd.DatetimeIndex, through_year: int) -> np.ndarray:
    """[52][county] mean DSCI per week of year over the years ≤ through_year, smoothed ±2 weeks."""
    keep = weeks.year.to_numpy() <= through_year
    out = np.full((52, dsci.shape[1]), np.nan, np.float32)
    for s in range(52):
        m = keep & (woy == s)
        if m.any():
            out[s] = np.nanmean(dsci[m], axis=0)
    pad = np.concatenate([out[-2:], out, out[:2]])
    return np.stack([np.nanmean(pad[s:s + 5], axis=0) for s in range(52)])


def daily_departures(through_year: int) -> dict[str, np.ndarray]:
    """[day][county] departures of the 30-day water balance, 30-day rain and soil moisture from their normals through the origin."""
    ch = app_channels(); sl = B.slots()
    return {name: ch[name] - normal_through(ch[name], through_year, name == 'soil')[sl] for name in ('wb30', 'rain30', 'soil')}


def rows(W: dict, dep: dict, normal: np.ndarray, origins: np.ndarray, ks: list[int], with_target: bool = True) -> pd.DataFrame:
    """Rows for the given origin week indexes × horizons × counties."""
    n_c = W['dsci'].shape[1]; parts = []
    for k in ks:
        for w in origins:
            if with_target and w + k >= len(W['weeks']):
                continue
            di = W['day_index'][w]
            f = {'dsci': W['dsci'][w], 'dsci_l4': W['dsci'][max(w - 4, 0)], 'dsci_l8': W['dsci'][max(w - 8, 0)], 'dsci_l12': W['dsci'][max(w - 12, 0)]}
            for j in range(5):
                f[f'd{j}'] = W[f'd{j}'][w]
            f['wb30_anom'] = dep['wb30'][di]; f['rain30_anom'] = dep['rain30'][di]; f['soil_anom'] = dep['soil'][di]
            ang = 2 * np.pi * W['woy'][w] / 52
            f['woy_sin'] = np.full(n_c, np.sin(ang), np.float32); f['woy_cos'] = np.full(n_c, np.cos(ang), np.float32)
            f['normal_now'] = normal[W['woy'][w]]; f['normal_gap'] = normal[(W['woy'][w] + k) % 52] - normal[W['woy'][w]]
            f['k'] = np.full(n_c, k, np.float32)
            df = pd.DataFrame(f); df['w'] = w; df['county'] = np.arange(n_c)
            df['y'] = (W['dsci'][w + k] - W['dsci'][w]) if with_target else np.nan
            parts.append(df)
    return pd.concat(parts, ignore_index=True)


class DroughtPath:
    def __init__(self):
        self.m = None

    def fit(self, train: pd.DataFrame):
        import lightgbm as lgb
        tr = train[np.isfinite(train.y.to_numpy()) & np.isfinite(train.dsci.to_numpy())]
        self.m = lgb.LGBMRegressor(**PARAMS).fit(tr[FEATURES], tr.y)
        return self

    def predict(self, test: pd.DataFrame) -> np.ndarray:
        return self.m.predict(test[FEATURES])


def weekly_fade_curve(dep: np.ndarray, max_lag: int = MAX_LAG_WEEKS, step_counties: int = 2) -> np.ndarray:
    d = dep[:, ::step_counties]; r = np.ones(max_lag + 1, np.float32)
    for L in range(1, max_lag + 1):
        a, b = d[:-L].reshape(-1), d[L:].reshape(-1); ok = np.isfinite(a) & np.isfinite(b)
        r[L] = np.corrcoef(a[ok], b[ok])[0, 1] if ok.sum() > 1000 else 0.0
    r = np.minimum.accumulate(np.nan_to_num(r)); r[r < 0.05] = 0
    return r


def level_from_dsci(W: dict) -> np.ndarray:
    """The Drought Monitor level (0 none … 5 D4) most often seen at each 10-point DSCI bin, from the record."""
    worst = np.zeros_like(W['dsci'], dtype=np.int16)
    for j in range(5):
        worst = np.where(np.nansum(np.stack([W[f'd{m}'] for m in range(j, 5)]), 0) > 1, j + 1, worst)
    bins = np.clip((np.nan_to_num(W['dsci']) // 10).astype(int), 0, 50)
    table = np.zeros(51, np.int16)
    for b in range(51):
        m = bins == b
        table[b] = np.bincount(worst[m], minlength=6).argmax() if m.any() else table[b - 1] if b else 0
    return table
