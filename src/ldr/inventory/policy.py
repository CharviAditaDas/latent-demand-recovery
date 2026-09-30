"""Newsvendor decision layer (methodology v2 §12). Normalized costs: Co = 1, Cu = Cu/Co ratio."""

from __future__ import annotations

import numpy as np

COST_RATIOS = (0.25, 0.5, 1.0, 2.0, 4.0)
CO = 1.0


def critical_ratio(cu: float, co: float = CO) -> float:
    return cu / (cu + co)


# direct quantile level used for each cost ratio (D-021): CR rounded to the trained level
CR_LEVEL = {0.25: 0.20, 0.5: 0.3333, 1.0: 0.50, 2.0: 0.6667, 4.0: 0.80}


def quantile_for_ratio(ratio: float) -> float:
    q = CR_LEVEL[ratio]
    assert abs(q - critical_ratio(ratio)) < 1e-3, "trained quantile must equal the critical ratio"
    return q


def order_quantity(order_up_to: np.ndarray, inventory_position: np.ndarray) -> np.ndarray:
    """Q = max(0, S − IP)."""
    return np.maximum(0.0, np.asarray(order_up_to, float) - np.asarray(inventory_position, float))
