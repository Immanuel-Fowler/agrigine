"""Epsilon Beta (F2): frost risk by date. For every county and calendar day, the chance that another freeze comes after
this spring date, and the chance that a freeze has come by this fall date: the curves the app's frost layer reads, from
which the safe planting date and the freeze-date quantiles fall out consistently.

Candidates, all from the years ≤ the origin:
  empirical   the share of years whose last spring freeze fell on or after d (the baseline, the hackathon's curve)
  pooled      the same share over the county and its 8 nearest counties' years (a wider record, same shape)
  normal      a parametric tail: the county's freeze-date mean and sd, each shrunk toward its 8 neighbors' with
              w = n/(n+k), and the risk as the normal survival function. Smooth, and honest in the tails a 26-year record
              cannot resolve.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.neighbors import NearestNeighbors

from models.common import blocks as B, data as D

TARGETS = {'spring': 'last_spring_freeze_doy', 'fall': 'first_fall_freeze_doy'}
DAYS = {'spring': np.arange(1, 221), 'fall': np.arange(200, 367)}       # the days the curve is scored on
K_NEIGHBORS = 8
K_SHRINK = 8.0
SAFE = 0.10
YEARS = np.array(D.YEARS)


def table(target: str):
    """[county × year] freeze day of year (NaN when no freeze that half-year), the counties and their neighbors."""
    fz = D.freeze()
    w = fz.pivot_table(index='fips', columns='year', values=TARGETS[target]).reindex(columns=D.YEARS)
    fips = w.index.to_numpy(); arr = w.to_numpy(np.float32)
    S = B.place().set_index('fips').reindex(fips)
    pts = S[['lat', 'lon']].to_numpy()
    nb = NearestNeighbors(n_neighbors=K_NEIGHBORS + 1).fit(pts).kneighbors(pts, return_distance=False)[:, 1:]
    return arr, fips, nb, S


def curves(arr: np.ndarray, nb: np.ndarray, through: int, target: str) -> dict[str, np.ndarray]:
    """[county × day] risk for each candidate from the years ≤ through. Spring: P(last freeze ≥ d); fall: P(first freeze ≤ d).
    A year with no freeze counts as 'no risk' (spring) / 'no freeze by any date' (fall)."""
    days = DAYS[target]
    keep = YEARS <= through
    v = arr[:, keep]
    def share(vals):
        n = np.isfinite(vals).sum(1, keepdims=True) + (~np.isfinite(vals)).sum(1, keepdims=True)   # every year counts
        if target == 'spring':
            hit = np.stack([(np.nan_to_num(vals, nan=-1) >= d).sum(1) for d in days], 1)
        else:
            hit = np.stack([(np.nan_to_num(vals, nan=10_000) <= d).sum(1) for d in days], 1)
        return hit / np.maximum(n, 1)
    own = share(v)
    pooled_vals = np.concatenate([v] + [v[nb[:, j]] for j in range(nb.shape[1])], 1)
    pooled = share(pooled_vals)
    # Parametric: mean and sd per county, shrunk toward the neighbors'.
    n = np.isfinite(v).sum(1); mu = np.nanmean(v, 1); sd = np.nanstd(v, 1)
    mu_nb = np.nanmean(np.stack([mu[nb[:, j]] for j in range(nb.shape[1])], 1), 1); sd_nb = np.nanmean(np.stack([sd[nb[:, j]] for j in range(nb.shape[1])], 1), 1)
    w = n / (n + K_SHRINK)
    mu_s = np.where(np.isfinite(mu), w * mu + (1 - w) * mu_nb, mu_nb); sd_s = np.maximum(np.where(np.isfinite(sd), w * sd + (1 - w) * sd_nb, sd_nb), 3.0)
    z = (days[None, :] - mu_s[:, None]) / sd_s[:, None]
    normal_curve = (1 - norm.cdf(z)) if target == 'spring' else norm.cdf(z)
    # Counties that never freeze in a half-year (no finite dates) have no risk / never a freeze.
    none = n == 0
    normal_curve[none] = 0.0
    # Share of years with any freeze caps the parametric curve (years with no freeze are real).
    any_share = np.isfinite(v).mean(1)
    normal_curve = normal_curve * any_share[:, None]
    return {'empirical': own.astype(np.float32), 'pooled': pooled.astype(np.float32), 'normal': normal_curve.astype(np.float32)}


def truth(arr: np.ndarray, year: int, target: str) -> np.ndarray:
    """[county × day] 1 if the year's freeze makes the day risky (spring: last ≥ d; fall: first ≤ d), 0 otherwise."""
    days = DAYS[target]; v = arr[:, YEARS == year][:, 0]
    if target == 'spring':
        return (np.nan_to_num(v, nan=-1)[:, None] >= days[None, :]).astype(np.float32)
    return (np.nan_to_num(v, nan=10_000)[:, None] <= days[None, :]).astype(np.float32)


def safe_date(curve: np.ndarray, target: str) -> np.ndarray:
    """Spring: the first day whose risk is ≤ 10%; fall: the last day whose risk is ≤ 10% (the frost-free end)."""
    days = DAYS[target]
    if target == 'spring':
        ok = curve <= SAFE
        return np.where(ok.any(1), days[np.argmax(ok, 1)], days[-1]).astype(np.float32)
    ok = curve <= SAFE
    last_ok = np.where(ok, days[None, :], 0).max(1)
    return np.where(ok.any(1), last_ok, days[0]).astype(np.float32)


def quantile_from_curve(curve: np.ndarray, target: str, q: float) -> np.ndarray:
    """The day where the curve crosses q: spring P(last ≥ d) = q gives the (1−q) quantile of the last-freeze date."""
    days = DAYS[target]
    if target == 'spring':
        ok = curve <= q
        return np.where(ok.any(1), days[np.argmax(ok, 1)], days[-1]).astype(np.float32)
    ok = curve >= q
    return np.where(ok.any(1), days[np.argmax(ok, 1)], days[-1]).astype(np.float32)
