"""Delta Delta (D3): the storage channels past the records (soil moisture, 30-day water balance, 30-day rain, days since
rain) as a departure from the calendar-day normal that fades from where it stood on the last recorded day.

Baseline: the normal alone (the departure is 0 from day one). Candidate 1, the measured fade: departure(last day) × r[L],
with r the lag-L autocorrelation of the departures pooled over counties, forced non-increasing and cut to 0 once below
0.05 (the hackathon's method). Candidate 2, AR(2) per county on the departures (Yule–Walker from the county's own lag-1
and lag-2 autocorrelations), iterated forward. The channels are the app's: computed here exactly as pipeline/build_app.py
derives them from the daily weather.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D

CHANNELS = ['soil', 'wb30', 'rain30', 'dry']
MAX_LAG = 400
LEADS = [('1–30 days', 1, 30), ('31–90 days', 31, 90), ('91–180 days', 91, 180), ('181–365 days', 181, 365)]


def app_channels() -> dict[str, np.ndarray]:
    """[day][county] float32 for the four storage channels, as the app derives them."""
    rain, et0, soil = np.asarray(D.daily('pcpn_mm')), np.asarray(D.daily('et0_mm')), np.asarray(D.daily('soil_wetness_pct'))
    rain30 = pd.DataFrame(rain).rolling(30, min_periods=30).sum().to_numpy(np.float32)
    wb30 = (rain30 - pd.DataFrame(et0).rolling(30, min_periods=30).sum().to_numpy(np.float32)).astype(np.float32)
    steps = np.arange(len(D.DATES), dtype=float)[:, None].repeat(rain.shape[1], 1)
    last_wet = pd.DataFrame(np.where(rain >= 2.5, steps, np.nan)).ffill().to_numpy()
    dry = np.where(np.isfinite(rain), np.clip(steps - last_wet, 0, 365), np.nan).astype(np.float32)
    return {'soil': soil.astype(np.float32), 'wb30': wb30, 'rain30': rain30, 'dry': dry}


def normal_through(arr: np.ndarray, through_year: int, smooth: bool) -> np.ndarray:
    """[slot][county] calendar-day mean over the years ≤ through_year, smoothed ±7 days for the smooth channels."""
    sl = B.slots(); yrs = D.DATES.year.to_numpy(); keep = yrs <= through_year
    out = np.full((366, arr.shape[1]), np.nan, np.float32)
    for s in range(366):
        m = keep & (sl == s)
        if m.any():
            out[s] = np.nanmean(arr[m], axis=0)
    if smooth:
        pad = np.concatenate([out[-7:], out, out[:7]])
        out = np.stack([np.nanmean(pad[s:s + 15], axis=0) for s in range(366)])
    return out


def fade_curve(dep: np.ndarray, max_lag: int = MAX_LAG, step_counties: int = 3) -> np.ndarray:
    """r[L] for L = 0..max_lag: lag autocorrelation of the departures pooled over every step_counties-th county, monotone, 0 under 0.05."""
    d = dep[:, ::step_counties]
    r = np.ones(max_lag + 1, np.float32)
    for L in range(1, max_lag + 1):
        a, b = d[:-L].reshape(-1), d[L:].reshape(-1); ok = np.isfinite(a) & np.isfinite(b)
        r[L] = np.corrcoef(a[ok], b[ok])[0, 1] if ok.sum() > 1000 else 0.0
    r = np.minimum.accumulate(np.nan_to_num(r)); r[r < 0.05] = 0
    return r


def ar2_coefficients(dep: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-county AR(2) by Yule–Walker from its own lag-1 and lag-2 autocorrelations of the departures."""
    def lag_corr(L):
        a, b = dep[:-L], dep[L:]; ok = np.isfinite(a) & np.isfinite(b)
        a = np.where(ok, a, 0.0); b = np.where(ok, b, 0.0); n = ok.sum(0)
        ma = a.sum(0) / np.maximum(n, 1); mb = b.sum(0) / np.maximum(n, 1)
        cov = ((a - ma) * (b - mb) * ok).sum(0); va = (((a - ma) ** 2) * ok).sum(0); vb = (((b - mb) ** 2) * ok).sum(0)
        return np.where(n > 100, cov / np.sqrt(np.maximum(va * vb, 1e-9)), 0.0)
    r1, r2 = lag_corr(1), lag_corr(2)
    den = np.maximum(1 - r1 ** 2, 1e-6)
    phi1 = r1 * (1 - r2) / den; phi2 = (r2 - r1 ** 2) / den
    # Keep the process stationary and damped: clip to the AR(2) triangle.
    phi2 = np.clip(phi2, -0.999, 0.999); phi1 = np.clip(phi1, -(1 - phi2) + 1e-3, (1 - phi2) - 1e-3)
    return phi1.astype(np.float32), phi2.astype(np.float32)


def ar2_path(d0: np.ndarray, d1: np.ndarray, phi1: np.ndarray, phi2: np.ndarray, leads: int) -> np.ndarray:
    """[lead][county] departures from the last two known values (d1 = last day, d0 = the day before)."""
    out = np.empty((leads, len(d1)), np.float32); prev2, prev1 = np.nan_to_num(d0), np.nan_to_num(d1)
    for h in range(leads):
        cur = phi1 * prev1 + phi2 * prev2
        out[h] = cur; prev2, prev1 = prev1, cur
    return out


def fade_path(d1: np.ndarray, r: np.ndarray, leads: int) -> np.ndarray:
    lags = np.arange(1, leads + 1); rr = np.where(lags <= len(r) - 1, r[np.minimum(lags, len(r) - 1)], 0.0)
    return (np.nan_to_num(d1)[None, :] * rr[:, None]).astype(np.float32)
