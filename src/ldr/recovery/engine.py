"""Masked evaluation and natural-stockout recovery (methodology v2 §7–§9)."""

from __future__ import annotations

import numpy as np

from ldr.data.cube import Cube
from ldr.recovery.features import Profiles
from ldr.recovery.masking import apply_mask


def masked_evaluation(method, cube: Cube, prof: Profiles, y: np.ndarray, so: np.ndarray, mask: np.ndarray) -> dict:
    """Hide the known values on ``mask``, recover them, and return hourly and day-level results.

    ``y`` holds the true observed sales. Models only see the masked copy.
    """
    ym, sm = apply_mask(y, so, mask)
    yhat = method.predict(cube, prof, ym, sm, mask)  # masked input sales are 0, so predict == recover
    truth = y[mask].astype(np.float64)
    ii, dd, _ = np.nonzero(mask)
    N, D = mask.shape[:2]
    flat = ii * D + dd
    true_masked = np.bincount(flat, weights=truth, minlength=N * D).reshape(N, D)
    rec_masked = np.bincount(flat, weights=yhat, minlength=N * D).reshape(N, D)
    mday = mask.any(2)
    si, sd = np.nonzero(mday)
    true_day = cube.sale_amount[si, sd].astype(np.float64)
    observed_part = true_day - true_masked[si, sd]
    return {
        "hour_true": truth, "hour_pred": yhat, "hour_series": ii, "hour_day": dd,
        "day_series": si, "day_day": sd, "day_true": true_day,
        "day_pred": observed_part + rec_masked[si, sd], "day_rec": rec_masked[si, sd], "day_observed_part": observed_part,
    }


def recover_natural(method, cube: Cube, prof: Profiles, y: np.ndarray, so: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Recover every natural stockout hour in the window.

    Returns:
    - ``rec_part``: (N, D) recovered demand in stockout hours;
    - ``daily``: (N, D) recovered daily demand = observed day total − observed sales in stockout
      hours + recovered demand in stockout hours.

    In-stock and overnight hours keep their observed sales (D-023).
    """
    rec = method.recover(cube, prof, y, so, so)
    ii, dd, _ = np.nonzero(so)
    N, D = so.shape[:2]
    flat = ii * D + dd
    rec_part = np.bincount(flat, weights=rec, minlength=N * D).reshape(N, D)
    obs_part = np.bincount(flat, weights=y[so].astype(np.float64), minlength=N * D).reshape(N, D)
    daily = cube.sale_amount.astype(np.float64) - obs_part + rec_part
    return rec_part, daily
