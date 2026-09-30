"""Normalized split-conformal intervals for daily recovered demand (methodology v2 §10, D-011).

score s = |y − ŷ| / (ŷ_rec + δ), where ŷ_rec is the recovered (inferred) part of the day and δ is
the median ŷ_rec over the calibration set. q̂ is the ⌈(n+1)(1−α)⌉-th smallest score.
Interval: [max(observed part, ŷ − q̂(ŷ_rec+δ)), ŷ + q̂(ŷ_rec+δ)].
Calibration uses validation masking results only.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EPS = 1e-6
LABELS = ("HIGH", "MEDIUM", "LOW")


@dataclass
class Conformal:
    alpha: float = 0.10
    qhat: float = float("nan")
    delta: float = float("nan")
    n_cal: int = 0
    ru_thresholds: tuple[float, float] = (float("nan"), float("nan"))

    def fit(self, y_true: np.ndarray, y_hat: np.ndarray, y_rec: np.ndarray) -> Conformal:
        y_true, y_hat, y_rec = map(lambda a: np.asarray(a, float), (y_true, y_hat, y_rec))
        self.delta = float(max(np.median(y_rec), EPS))
        s = np.abs(y_true - y_hat) / (y_rec + self.delta)
        n = len(s)
        k = int(np.ceil((n + 1) * (1 - self.alpha)))
        self.qhat = float(np.sort(s)[min(k, n) - 1])
        self.n_cal = n
        lo, hi = self.interval(y_hat, y_rec, y_hat - y_rec)
        ru = relative_uncertainty(lo, hi, y_hat)
        self.ru_thresholds = tuple(float(v) for v in np.quantile(ru, [1 / 3, 2 / 3]))
        return self

    def interval(self, y_hat, y_rec, observed_part) -> tuple[np.ndarray, np.ndarray]:
        y_hat, y_rec, observed_part = map(lambda a: np.asarray(a, float), (y_hat, y_rec, observed_part))
        half = self.qhat * (y_rec + self.delta)
        return np.maximum(observed_part, y_hat - half), y_hat + half

    def confidence(self, ru: np.ndarray) -> np.ndarray:
        """HIGH / MEDIUM / LOW by the validation RU terciles."""
        t1, t2 = self.ru_thresholds
        return np.where(ru <= t1, LABELS[0], np.where(ru <= t2, LABELS[1], LABELS[2]))


def relative_uncertainty(lo, hi, y_hat) -> np.ndarray:
    return (np.asarray(hi) - np.asarray(lo)) / np.maximum(np.asarray(y_hat, float), EPS)


def coverage(y_true, lo, hi) -> float:
    y_true = np.asarray(y_true)
    return float(((y_true >= lo) & (y_true <= hi)).mean()) if y_true.size else float("nan")


CONFIDENCE_EXPLANATION = {
    "HIGH": "Recovery interval is narrow relative to the estimate (lowest third of validation uncertainty).",
    "MEDIUM": "Moderate recovery uncertainty (middle third of validation uncertainty).",
    "LOW": "Wide recovery interval relative to the estimate (highest third of validation uncertainty); "
           "treat the recovered demand with caution.",
    "NOT_NEEDED": "No stockout-censored days in the reference window: observed sales are used directly.",
}
