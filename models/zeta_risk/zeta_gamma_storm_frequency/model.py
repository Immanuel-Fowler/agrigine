"""Zeta Gamma (R2): damaging storm reports per county and crop season, one season ahead. A Poisson rate: the county's own
mean rate through the origin shrunk toward its climate region's, w = n/(n+k), times a national reporting factor (a line
through the national yearly count, since NOAA's reporting has grown). Baseline: the county's own mean through the
origin, which is what the app shows for 2026–2028. Damage dollars stay the county average: the top 1% of county-years
hold most of them and no rate model should promise otherwise.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from models.common import blocks as B, data as D

DAMAGING = {'Hail': 0, 'Thunderstorm Wind': 1, 'High Wind': 1, 'Strong Wind': 1, 'Tornado': 2, 'Flash Flood': 3, 'Flood': 3}
KS = [0, 2, 5, 10, 20, 50]


def season_counts() -> pd.DataFrame:
    """County × crop × year: damaging storm reports in the crop window, by type and in total."""
    st = D.storms(); st = st[st.type.isin(DAMAGING)].copy(); st['t'] = st.type.map(DAMAGING)
    st['day'] = (pd.to_datetime(st.date) - D.DATES[0]).dt.days
    rows = []
    for crop in D.CROPS:
        for y in D.YEARS:
            a, b = D.season_days(crop, y)
            ev = st[(st.day >= a) & (st.day <= b)]
            c = ev.groupby(['fips', 't']).size().unstack('t').reindex(columns=range(4)).fillna(0)
            c.columns = [f'storm_{t}' for t in range(4)]; c['total'] = c.sum(1); c['crop'] = crop; c['year'] = y
            rows.append(c.reset_index())
    counts = pd.concat(rows, ignore_index=True)
    # Every county × crop × year, zeros where nothing was reported.
    full = pd.MultiIndex.from_product([list(D.order()), D.CROPS, D.YEARS], names=['fips', 'crop', 'year']).to_frame(index=False)
    counts = full.merge(counts, on=['fips', 'crop', 'year'], how='left').fillna(0)
    return counts.merge(B.place()[['fips', 'region']], on='fips', how='left')


def rate_forecast(counts: pd.DataFrame, through: int, k: float, year_term: bool) -> pd.DataFrame:
    """Per county × crop: the shrunk rate for the season after `through`, and the plain county mean (the baseline)."""
    h = counts[counts.year.le(through)]
    own = h.groupby(['fips', 'crop']).total.agg(['mean', 'count']).reset_index().rename(columns={'mean': 'own', 'count': 'n'})
    reg = h.merge(own[['fips', 'crop']], on=['fips', 'crop']).groupby(['region', 'crop']).total.mean().rename('region_rate').reset_index()
    out = own.merge(counts[['fips', 'crop', 'region']].drop_duplicates(), on=['fips', 'crop']).merge(reg, on=['region', 'crop'], how='left')
    w = out.n / (out.n + k); out['rate'] = w * out.own + (1 - w) * out.region_rate.fillna(out.own)
    if year_term:
        nat = h.groupby('year').total.sum(); x = nat.index.to_numpy(float); yv = nat.to_numpy(float)
        b, a = np.polyfit(x, yv, 1) if len(x) >= 5 else (0.0, yv.mean())
        factor = (a + b * (through + 1)) / max(yv.mean(), 1e-9)
        out['rate'] = out.rate * max(factor, 0.2)
    out['baseline'] = out.own
    return out[['fips', 'crop', 'rate', 'baseline', 'n']]
