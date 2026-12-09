"""Diagnostic accuracy of one binary finding, with bootstrap confidence intervals.

All functions take numpy arrays: `truth` (bool, the cardiologists' label),
`score` (model probability) and `threshold` (the model authors' cut-off).
Plain numpy, no scikit-learn: the formulas fit on one screen and can be read.
"""

from __future__ import annotations

import numpy as np

BOOTSTRAP = 2000
SEED = 20261209


def auroc(truth: np.ndarray, score: np.ndarray) -> float:
    """Area under the ROC curve: the probability that a random positive gets a
    higher score than a random negative (ties count half), via ranks
    (Mann-Whitney U). NaN if one class is missing."""
    truth = truth.astype(bool)
    n_pos, n_neg = int(truth.sum()), int((~truth).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    sorted_scores = score[order]
    # average ranks for ties
    _, first, counts = np.unique(sorted_scores, return_index=True, return_counts=True)
    average = first + (counts + 1) / 2
    ranks[order] = np.repeat(average, counts)
    u = ranks[truth].sum() - n_pos * (n_pos + 1) / 2
    return float(u / (n_pos * n_neg))


def counts(truth: np.ndarray, predicted: np.ndarray) -> dict[str, int]:
    truth, predicted = truth.astype(bool), predicted.astype(bool)
    return {
        "tp": int((truth & predicted).sum()),
        "fp": int((~truth & predicted).sum()),
        "fn": int((truth & ~predicted).sum()),
        "tn": int((~truth & ~predicted).sum()),
    }


def _ratio(a: float, b: float) -> float:
    return a / b if b else float("nan")


def rates(c: dict[str, int]) -> dict[str, float]:
    """Sensitivity, specificity, positive predictive value, F1 from counts."""
    tp, fp, fn, tn = c["tp"], c["fp"], c["fn"], c["tn"]
    return {
        "sensitivity": _ratio(tp, tp + fn),
        "specificity": _ratio(tn, tn + fp),
        "ppv": _ratio(tp, tp + fp),
        "f1": _ratio(2 * tp, 2 * tp + fp + fn),
    }


def _round(value: float) -> float | None:
    """Rounded for the report; None (JSON null) for an undefined value."""
    return None if np.isnan(value) else round(float(value), 4)


def evaluate(truth: np.ndarray, score: np.ndarray, threshold: float) -> dict:
    """Counts, rates at the threshold and AUROC, each rate and the AUROC with
    a 95 % percentile bootstrap interval (records resampled with replacement)."""
    truth = truth.astype(bool)
    predicted = score > threshold
    c = counts(truth, predicted)
    point = {**rates(c), "auroc": auroc(truth, score)}
    rng = np.random.default_rng(SEED)
    samples: dict[str, list[float]] = {k: [] for k in point}
    n = len(truth)
    for _ in range(BOOTSTRAP):
        index = rng.integers(0, n, n)
        t, s = truth[index], score[index]
        r = {**rates(counts(t, s > threshold)), "auroc": auroc(t, s)}
        for k, v in r.items():
            samples[k].append(v)
    result: dict = {"n": n, "positives": int(truth.sum()), **c}
    for k, v in point.items():
        values = np.array(samples[k])
        values = values[~np.isnan(values)]
        low, high = np.percentile(values, [2.5, 97.5]) if len(values) else (np.nan, np.nan)
        result[k] = {"value": _round(v), "ci95": [_round(low), _round(high)]}
    return result
