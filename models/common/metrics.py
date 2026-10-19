"""Scores. Every function takes numpy arrays with NaN allowed in predictions (NaN rows are dropped and counted)."""
from __future__ import annotations

import numpy as np


def _ok(*arrs):
    m = np.ones(len(arrs[0]), bool)
    for a in arrs:
        m &= np.isfinite(np.asarray(a, float))
    return m


def mae(pred, truth) -> float:
    pred, truth = np.asarray(pred, float), np.asarray(truth, float)
    m = _ok(pred, truth)
    return float(np.mean(np.abs(pred[m] - truth[m]))) if m.any() else float('nan')


def bias(pred, truth) -> float:
    pred, truth = np.asarray(pred, float), np.asarray(truth, float)
    m = _ok(pred, truth)
    return float(np.mean(pred[m] - truth[m])) if m.any() else float('nan')


def pinball(pred, truth, alpha: float) -> float:
    pred, truth = np.asarray(pred, float), np.asarray(truth, float)
    m = _ok(pred, truth)
    d = truth[m] - pred[m]
    return float(np.mean(np.maximum(alpha * d, (alpha - 1) * d))) if m.any() else float('nan')


def coverage(lo, hi, truth) -> float:
    """Share of outcomes inside [lo, hi]; an 80% interval should score about 0.80."""
    lo, hi, truth = (np.asarray(a, float) for a in (lo, hi, truth))
    m = _ok(lo, hi, truth)
    return float(np.mean((truth[m] >= lo[m]) & (truth[m] <= hi[m]))) if m.any() else float('nan')


def brier(prob, label) -> float:
    prob, label = np.asarray(prob, float), np.asarray(label, float)
    m = _ok(prob, label)
    return float(np.mean((prob[m] - label[m]) ** 2)) if m.any() else float('nan')


def auc(prob, label) -> float:
    from sklearn.metrics import roc_auc_score
    prob, label = np.asarray(prob, float), np.asarray(label, float)
    m = _ok(prob, label)
    if m.sum() < 2 or len(np.unique(label[m])) < 2:
        return float('nan')
    return float(roc_auc_score(label[m], prob[m]))


def poisson_deviance(pred, truth) -> float:
    pred, truth = np.asarray(pred, float), np.asarray(truth, float)
    m = _ok(pred, truth) & (pred > 0)
    y, mu = truth[m], pred[m]
    with np.errstate(divide='ignore', invalid='ignore'):
        t = np.where(y > 0, y * np.log(y / mu), 0.0)
    return float(2 * np.mean(t - (y - mu))) if m.any() else float('nan')


def decile_lift(score, amount, top=0.1) -> float:
    """Share of the total amount that sits in the top `top` share of rows by predicted score."""
    score, amount = np.asarray(score, float), np.asarray(amount, float)
    m = _ok(score, amount)
    if not m.any() or amount[m].sum() <= 0:
        return float('nan')
    k = max(1, int(round(top * m.sum())))
    idx = np.argsort(-score[m])[:k]
    return float(amount[m][idx].sum() / amount[m].sum())


def skill(model_err: float, baseline_err: float) -> float:
    """1 − error(model) / error(baseline). Positive is better than the baseline."""
    if not np.isfinite(model_err) or not np.isfinite(baseline_err) or baseline_err == 0:
        return float('nan')
    return float(1 - model_err / baseline_err)


MIN_GAIN = 0.05


def decide(s: float) -> str:
    """The 5% rule: the model serves the app only when it cuts the baseline's error by at least 5%."""
    return 'model' if np.isfinite(s) and s >= MIN_GAIN else 'baseline'
