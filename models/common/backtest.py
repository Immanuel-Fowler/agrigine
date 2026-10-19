"""The rolling-origin backtest every model runs (PLAN.md § 1 and § 3.3).

A season model gets `season_folds`: for each test year Y and horizon h, train = rows whose answer year ≤ Y − h, test
= rows whose answer year = Y. A daily model gets `daily_folds`: train days whose label window closes before Y, test
days in Y. Scores pool over the ten test years (not averaged per year).

`run_season_backtest` takes a model class with fit(train) / predict(test) and a baseline callable and returns the
scores dict that registry.Card expects, plus the pooled predictions for inspection.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

import numpy as np
import pandas as pd

from . import data as D
from . import metrics as M


@dataclass
class Fold:
    test_year: int
    horizon: int
    train: pd.DataFrame
    test: pd.DataFrame


def season_folds(rows: pd.DataFrame, horizon: int = 1, test_years: Iterable[int] = D.TEST_YEARS, answer_col='target_year',
                 min_train=50, min_test=5) -> list[Fold]:
    """`rows` has one row per place and origin year with `target_year` = origin + horizon and the answer in `y`."""
    known = rows[rows.y.notna()]
    out = []
    for Y in test_years:
        tr, te = known[known[answer_col] <= Y - horizon], known[known[answer_col] == Y]
        if len(tr) >= min_train and len(te) >= min_test:
            out.append(Fold(Y, horizon, tr, te))
    return out


def daily_train_days(test_year: int, label_days: int, first_day: int = 17, step: int = 7) -> np.ndarray:
    """Every `step`-th day from `first_day` to the last day whose label window ends before the test year."""
    last = D.day_index(pd.Timestamp(test_year - 1, 12, 31)) - label_days
    return np.arange(first_day, last, step)


def test_days(year: int) -> np.ndarray:
    yrs = D.DATES.year.to_numpy()
    return np.where(yrs == year)[0]


@dataclass
class SeasonResult:
    scores: dict
    preds: pd.DataFrame
    seconds: float
    by_region: dict = field(default_factory=dict)


def run_season_backtest(make_model: Callable[[], object], baseline: Callable[[pd.DataFrame, pd.DataFrame], np.ndarray],
                        rows: pd.DataFrame, horizons=(1,), test_years=D.TEST_YEARS, metric: str = 'mae',
                        interval: bool = False, region_col: str | None = 'region') -> SeasonResult:
    """Fits a fresh model per fold, scores pooled over the test years for each horizon. `baseline(train, test)` returns
    the baseline prediction for the test rows. With `interval`, the model must offer predict_interval(test) → (lo, hi)."""
    t0 = time.time()
    parts = []
    for h in horizons:
        for f in season_folds(rows, h, test_years):
            model = make_model()
            model.fit(f.train, h)
            p = f.test[['fips', 'crop', 'target_year', 'y'] + ([region_col] if region_col and region_col in f.test else [])].copy()
            p['h'] = h; p['pred'] = np.asarray(model.predict(f.test, h), float); p['base'] = np.asarray(baseline(f.train, f.test), float)
            if interval:
                lo, hi = model.predict_interval(f.test, h); p['lo'], p['hi'] = lo, hi
            parts.append(p)
    preds = pd.concat(parts, ignore_index=True)
    scores = {}
    for h, g in preds.groupby('h'):
        s = {'n': int(g.y.notna().sum())}
        if metric == 'mae':
            s['mae_model'], s['mae_baseline'] = M.mae(g.pred, g.y), M.mae(g.base, g.y)
            s['bias_model'], s['bias_baseline'] = M.bias(g.pred, g.y), M.bias(g.base, g.y)
            s['skill'] = M.skill(s['mae_model'], s['mae_baseline'])
        if interval:
            s['coverage'] = M.coverage(g.lo, g.hi, g.y)
        s['decision'] = M.decide(s.get('skill', float('nan')))
        scores[str(h)] = s
    by_region = {}
    if region_col and region_col in preds:
        for (h, r), g in preds.groupby(['h', region_col]):
            by_region.setdefault(str(h), {})[r] = {'n': int(g.y.notna().sum()), 'mae_model': M.mae(g.pred, g.y), 'mae_baseline': M.mae(g.base, g.y), 'skill': M.skill(M.mae(g.pred, g.y), M.mae(g.base, g.y))}
    return SeasonResult(scores, preds, time.time() - t0, by_region)
