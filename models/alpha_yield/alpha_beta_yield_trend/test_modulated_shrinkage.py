"""PLAN § 5a #5: does letting soil or irrigation set the shrinkage weight help the yield trend?

The served model shrinks a county's Huber slope toward its state's with w = n/(n+k). Here k varies by county,
k_eff = k · exp(b · z), with z the standardized drought-prone share of the soil (dry, variable counties shrink more
when b > 0) or the standardized dryland share (1 − irrigated share). Every variant is backtested on horizon 1 for every
crop against the plain OLS trend (what serves) and the expanding mean, and the result goes to
outputs/alpha_beta/modulated_shrinkage.json and the card's notes.

    python -m models.alpha_yield.alpha_beta_yield_trend.test_modulated_shrinkage
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from models.common import backtest as BT, blocks as B, data as D, metrics as M
from .model import YieldTrend, baseline_expanding_mean, huber_lines, rows_for

OUT = D.OUT / 'alpha_beta'
KS = (6, 24)
BS = (-1.0, 1.0)
MODS = ('droughty_pct', 'dryland_share')


class ModulatedTrend(YieldTrend):
    def __init__(self, k, crop, lines, col, b):
        super().__init__(k, crop, lines, 'huber'); self.col, self.b = col, b

    def predict(self, test, horizon):
        t = test.merge(self.lines, on=['fips', 'year'], how='left')
        z = t[self.col].to_numpy(float); z = (z - np.nanmean(z)) / (np.nanstd(z) + 1e-9); z = np.nan_to_num(z)
        k = self.k * np.exp(self.b * z)
        state_slope = t.state_slope.fillna(0.0).to_numpy(float); n = t.h_n.fillna(0).to_numpy(float)
        w = n / (n + k)
        slope = w * t.h_slope.fillna(0).to_numpy(float) + (1 - w) * state_slope
        trend = t.h_level.to_numpy(float) + slope * horizon
        fallback = t.mean_through.to_numpy(float) + state_slope * horizon
        return np.where(np.isfinite(trend), trend, np.where(t.n_through.to_numpy() > 0, fallback, np.nan))


def main():
    L, S, U = B.history(), B.place(), B.land_use()
    res = {}
    for crop in D.CROPS:
        rows = rows_for(crop, L, 1).merge(S[['fips', 'droughty_pct']], on='fips', how='left')
        u = U[U.crop.eq(crop)][['fips', 'year', 'irrigated_share']]
        rows = rows.merge(u, on=['fips', 'year'], how='left'); rows['dryland_share'] = 1 - rows.irrigated_share.fillna(0)
        lines = huber_lines(crop, L)
        ols = BT.run_season_backtest(lambda: YieldTrend(0, crop, lines, 'ols'), baseline_expanding_mean, rows, horizons=(1,)).scores['1']
        r = {'ols': ols['mae_model'], 'mean': ols['mae_baseline'], 'n': ols['n'], 'variants': {}}
        for col in MODS:
            for k in KS:
                for b in BS:
                    s = BT.run_season_backtest(lambda: ModulatedTrend(k, crop, lines, col, b), baseline_expanding_mean, rows, horizons=(1,)).scores['1']
                    r['variants'][f'{col} k={k} b={b:+.0f}'] = s['mae_model']
        best = min(r['variants'], key=r['variants'].get)
        r['best'] = best; r['best_mae'] = r['variants'][best]; r['skill_vs_ols'] = M.skill(r['best_mae'], r['ols'])
        res[crop] = r
        print(f"{crop:9s} n={r['n']:,}  OLS {r['ols']:.3f}  best modulated {r['best_mae']:.3f} ({best})  vs OLS {r['skill_vs_ols']:+.1%}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'modulated_shrinkage.json').write_text(json.dumps(res, indent=1))
    note = 'Modulated shrinkage (PLAN § 5a #5): k_eff = k·exp(b·z), z = standardized drought-prone share or dryland share, k ∈ {6, 24}, b ∈ {−1, +1}; best variant vs the plain OLS trend on horizon 1: ' \
        + ', '.join(f"{c} {r['skill_vs_ols']:+.1%}" for c, r in res.items()) + '. None reaches the 5% that would replace the plain line.' if all(r['skill_vs_ols'] < M.MIN_GAIN for r in res.values()) else ''
    # Into the card's notes and its latest history copy, so BENCHMARKS.md carries it.
    for p in [OUT / 'card.json', *sorted((D.OUT / 'history' / 'alpha_beta').glob('*.json'))[-1:]]:
        c = json.loads(p.read_text()); c['notes'] = [n for n in c['notes'] if not n.startswith('Modulated shrinkage')] + [note]; p.write_text(json.dumps(c, indent=1))
    print(note)


if __name__ == '__main__':
    main()
