"""Raw vs recovered forecast divergence (owner definition, methodology v2 §11)."""

from __future__ import annotations

import numpy as np

REL_THRESHOLD = 0.10
ABS_THRESHOLD = 1.0
EPS = 1e-6


def divergence(raw, rec) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    raw, rec = np.asarray(raw, float), np.asarray(rec, float)
    absd = np.abs(rec - raw)
    reld = absd / np.maximum(np.abs(raw), EPS)
    return absd, reld, (reld >= REL_THRESHOLD) | (absd >= ABS_THRESHOLD)


def material_change(a, b) -> np.ndarray:
    """The same materiality rule, applied to any pair of quantities (e.g. order quantities)."""
    return divergence(a, b)[2]
