"""Newsvendor decision layer (methodology v2 §12). Normalized costs: Co = 1, Cu = Cu/Co ratio.

Final phase (D-032): every cost ratio maps to its *exact* critical ratio, and the order-up-to level
is the direct LightGBM forecast at that quantile. Nothing is rounded, interpolated or substituted.

| Cu/Co | CR = Cu/(Cu+Co) | forecast quantile |
|---|---|---|
| 0.25 | 0.20 | Q20 |
| 0.50 | 1/3  | Q33.3 |
| 1.00 | 0.50 | Q50 (frozen forecast-1.0 median) |
| 2.00 | 2/3  | Q66.7 |
| 4.00 | 0.80 | Q80 |
"""

from __future__ import annotations

import numpy as np

COST_RATIOS = (0.25, 0.5, 1.0, 2.0, 4.0)
CO = 1.0


def critical_ratio(cu: float, co: float = CO) -> float:
    return cu / (cu + co)


# forecast quantile used for each cost ratio: exactly the critical ratio
CR_LEVEL = {0.25: 0.20, 0.5: 1 / 3, 1.0: 0.50, 2.0: 2 / 3, 4.0: 0.80}
# key of that quantile in the decision-quantile arrays / tables, and its presentation name
QUANTILE_KEY = {0.25: "q20", 0.5: "q33", 1.0: "q50", 2.0: "q67", 4.0: "q80"}
QUANTILE_NAME = {0.25: "Q20", 0.5: "Q33.3", 1.0: "Q50", 2.0: "Q66.7", 4.0: "Q80"}


def quantile_for_ratio(ratio: float) -> float:
    """Forecast quantile level for a cost ratio. Only the five frozen scenarios are allowed."""
    if ratio not in CR_LEVEL:
        raise ValueError(f"Cu/Co = {ratio} is not one of the frozen cost scenarios {COST_RATIOS}")
    q = CR_LEVEL[ratio]
    assert abs(q - critical_ratio(ratio)) < 1e-12, "forecast quantile must equal the critical ratio"
    return q


def quantile_key(ratio: float) -> str:
    quantile_for_ratio(ratio)
    return QUANTILE_KEY[ratio]


def quantile_name(ratio: float) -> str:
    quantile_for_ratio(ratio)
    return QUANTILE_NAME[ratio]


def order_quantity(order_up_to: np.ndarray, inventory_position: np.ndarray) -> np.ndarray:
    """Q = max(0, S − IP)."""
    return np.maximum(0.0, np.asarray(order_up_to, float) - np.asarray(inventory_position, float))
