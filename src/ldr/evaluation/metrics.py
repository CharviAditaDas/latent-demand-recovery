"""Accuracy metrics (owner definitions, methodology v2 §9 and §11).

WAPE = Σ|y − ŷ| / Σ|y| · WPE = Σ(ŷ − y) / Σ|y| · MAE = mean|y − ŷ|.
A zero denominator returns NaN (reported as NA), never 0.
"""

from __future__ import annotations

import numpy as np


def _arr(a) -> np.ndarray:
    return np.asarray(a, dtype=np.float64)


def wape(y, yhat) -> float:
    y, yhat = _arr(y), _arr(yhat)
    d = np.abs(y).sum()
    return float(np.abs(y - yhat).sum() / d) if d > 0 else float("nan")


def wpe(y, yhat) -> float:
    y, yhat = _arr(y), _arr(yhat)
    d = np.abs(y).sum()
    return float((yhat - y).sum() / d) if d > 0 else float("nan")


def mae(y, yhat) -> float:
    y, yhat = _arr(y), _arr(yhat)
    return float(np.abs(y - yhat).mean()) if y.size else float("nan")


def summary(y, yhat) -> dict:
    y = _arr(y)
    return {"wape": wape(y, yhat), "wpe": wpe(y, yhat), "mae": mae(y, yhat), "n": int(y.size), "sum_true": float(y.sum())}


def ratio(num: float, den: float) -> float:
    """num/den with NA (NaN) for a zero denominator."""
    return float(num / den) if den > 0 else float("nan")
