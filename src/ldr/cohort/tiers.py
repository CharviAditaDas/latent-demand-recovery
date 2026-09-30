"""Population-aware tiers (methodology v2 §6.2, D-004). Not equal thirds.

- Volume: ABC classification on cumulative share of TRAIN-window sales (80 / 15 / 5).
- Stockout intensity: k = 3 natural breaks via deterministic 1-D k-means (the Jenks objective).
"""

from __future__ import annotations

import numpy as np

ABC_CUTS = (0.80, 0.95)
VOLUME_LABELS = ("A", "B", "C")
STOCKOUT_LABELS = ("Low", "Medium", "High")


def abc_tiers(volume: np.ndarray, cuts: tuple[float, float] = ABC_CUTS) -> tuple[np.ndarray, dict]:
    """Assign A/B/C by cumulative volume share (series sorted by volume, descending).

    A = series making up the first ``cuts[0]`` of total volume; B up to ``cuts[1]``; C the rest.
    Ties are resolved by the stable sort, so the result is deterministic.
    """
    v = np.asarray(volume, float)
    order = np.argsort(-v, kind="stable")
    cum = np.cumsum(v[order]) / v.sum()
    # A series belongs to A if the cumulative share *before* it is < cut (so the boundary series is included)
    before = np.concatenate(([0.0], cum[:-1]))
    lab_sorted = np.where(before < cuts[0], 0, np.where(before < cuts[1], 1, 2))
    labels = np.empty(len(v), dtype=object)
    labels[order] = np.array(VOLUME_LABELS, dtype=object)[lab_sorted]
    thresholds = {
        "A_min_volume": float(v[order][lab_sorted == 0].min()) if (lab_sorted == 0).any() else None,
        "B_min_volume": float(v[order][lab_sorted == 1].min()) if (lab_sorted == 1).any() else None,
        "cuts_cumulative_share": list(cuts),
    }
    return labels, thresholds


def natural_breaks(values: np.ndarray, k: int = 3, max_iter: int = 200) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic 1-D k-means (minimises within-class squared deviation, the Jenks objective).

    Initialised at the (2i+1)/(2k) quantiles. Returns (class index 0..k-1 by ascending value,
    breakpoints between classes).
    """
    x = np.asarray(values, float)
    c = np.quantile(x, [(2 * i + 1) / (2 * k) for i in range(k)])
    for _ in range(max_iter):
        b = (c[:-1] + c[1:]) / 2
        cls = np.searchsorted(b, x, side="right")
        new = np.array([x[cls == i].mean() if (cls == i).any() else c[i] for i in range(k)])
        if np.allclose(new, c, rtol=0, atol=1e-12):
            break
        c = np.sort(new)
    b = (c[:-1] + c[1:]) / 2
    return np.searchsorted(b, x, side="right"), b


def stockout_tiers(share: np.ndarray) -> tuple[np.ndarray, dict]:
    cls, breaks = natural_breaks(share, 3)
    labels = np.array(STOCKOUT_LABELS, dtype=object)[cls]
    return labels, {"breaks": [float(v) for v in breaks], "method": "1-D k-means (Jenks objective), k=3"}


def assign_with_thresholds(volume: np.ndarray, share: np.ndarray, thr: dict) -> tuple[np.ndarray, np.ndarray]:
    """Apply frozen population thresholds to other series (used for reporting subsets)."""
    v = np.asarray(volume, float)
    vt = np.where(v >= thr["volume"]["A_min_volume"], "A", np.where(v >= thr["volume"]["B_min_volume"], "B", "C"))
    b = thr["stockout"]["breaks"]
    st = np.array(STOCKOUT_LABELS, dtype=object)[np.searchsorted(b, np.asarray(share, float), side="right")]
    return vt.astype(object), st
