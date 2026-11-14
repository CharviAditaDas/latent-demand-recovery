"""Direct multi-horizon LightGBM quantile models (methodology v2 §11).

The fixed hyperparameters are identical for the raw and recovered pipelines, with no tuning and
no early stopping. Crossing quantiles are fixed by a minimum-change (L2 isotonic) projection.
"""

from __future__ import annotations

import numpy as np

from ldr.forecasting import features as FF

DISPLAY_QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)  # owner grid
# forecast-1.0 (FROZEN, Phase 3): rounded CR levels, trained for h = 1, 2 only (D-021). Kept so the
# frozen models and their committed hashes stay reproducible; the decision layer no longer uses them.
CR_QUANTILES = (0.20, 0.3333, 0.6667, 0.80)
POLICY_HORIZONS = (1, 2)
HORIZONS = tuple(range(1, 8))
N_THREADS = 3
BASE_SEED = 4000

PARAMS = {
    "objective": "quantile", "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 50,
    "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0,
    "num_threads": N_THREADS, "deterministic": True, "force_row_wise": True, "verbose": -1,
    "max_cat_to_onehot": 4, "cat_smooth": 10.0,
}
ROUNDS = 400


def model_grid(dev: bool) -> list[tuple[float, int]]:
    """(quantile, horizon) pairs to train. Dev = median only (validation accuracy)."""
    if dev:
        return [(0.50, h) for h in HORIZONS]
    grid = [(q, h) for q in DISPLAY_QUANTILES for h in HORIZONS]
    grid += [(q, h) for q in CR_QUANTILES for h in POLICY_HORIZONS]
    return grid


def seed_for(q: float, h: int) -> int:
    """Deterministic seed per model, identical across pipelines (4000 + index)."""
    levels = sorted(set(DISPLAY_QUANTILES) | set(CR_QUANTILES))
    return BASE_SEED + levels.index(q) * 10 + h


def train_one(X: np.ndarray, y: np.ndarray, q: float, h: int, seed: int | None = None):
    import lightgbm as lgb

    params = {**PARAMS, "alpha": q, "seed": seed_for(q, h) if seed is None else seed}
    cats = [FF.FEATURES.index(c) for c in FF.CATEGORICAL]
    ds = lgb.Dataset(X, y, feature_name=list(FF.FEATURES), categorical_feature=cats, free_raw_data=True)
    return lgb.train(params, ds, ROUNDS)


def isotonic_rows(Q: np.ndarray) -> np.ndarray:
    """Minimum-change monotone correction per row (L2 isotonic regression, equal weights).

    Solution: ŷ_i = max_{j≤i} min_{k≥i} mean(q_j..q_k). Exact for any number of levels.
    """
    Q = np.asarray(Q, np.float64)
    n = Q.shape[1]
    cs = np.concatenate([np.zeros((Q.shape[0], 1)), np.cumsum(Q, 1)], 1)
    out = np.empty_like(Q)
    for i in range(n):
        best = np.full(Q.shape[0], -np.inf)
        for j in range(i + 1):
            m = np.full(Q.shape[0], np.inf)
            for k in range(i, n):
                m = np.minimum(m, (cs[:, k + 1] - cs[:, j]) / (k - j + 1))
            best = np.maximum(best, m)
        out[:, i] = best
    return out


def pinball(y, q_pred, q: float) -> float:
    d = np.asarray(y) - np.asarray(q_pred)
    return float(np.mean(np.maximum(q * d, (q - 1) * d)))


# ---------------------------------------------------------------------------------------------
# forecast-1.1: Newsvendor decision-quantile extension (final phase, D-032/D-033)
#
# The same direct LightGBM quantile framework (PARAMS, ROUNDS, features, training origins) is fitted
# at the exact critical ratios for all seven horizons. No interpolation and no nearest-level
# substitution is used. The median is not refitted: the decision layer reuses the frozen q0.50.
# ---------------------------------------------------------------------------------------------
NV_QUANTILES = (0.20, 1 / 3, 2 / 3, 0.80)  # exact critical ratios of Cu/Co = 0.25, 0.5, 2, 4
NV_LEVELS = (0.20, 1 / 3, 0.50, 2 / 3, 0.80)  # full decision set; 0.50 = frozen q0.50
NV_LABEL = {0.20: "q20", 1 / 3: "q33", 0.50: "q50", 2 / 3: "q67", 0.80: "q80"}  # array/column keys
NV_DISPLAY = {"q20": "Q20", "q33": "Q33.3", "q50": "Q50", "q67": "Q66.7", "q80": "Q80"}
# Seed slots of 0.20 / 0.3333 / 0.6667 / 0.80 in the forecast-1.0 scheme, so q0.20 and q0.80 at
# h = 1, 2 are the very same models as in forecast-1.0 (verified by hash in the extension run).
_NV_SEED_SLOT = {0.20: 1, 1 / 3: 3, 2 / 3: 5, 0.80: 7}


def nv_seed(q: float, h: int) -> int:
    """Deterministic seed per extension model, identical across pipelines (4000 + slot·10 + h)."""
    return BASE_SEED + _NV_SEED_SLOT[q] * 10 + h


def nv_grid() -> list[tuple[float, int]]:
    """(quantile, horizon) pairs of the extension: four new levels × seven horizons."""
    return [(q, h) for q in NV_QUANTILES for h in HORIZONS]


def decision_set(q20, q33, q50, q67, q80) -> tuple[np.ndarray, ...]:
    """Non-crossing decision quantiles around the frozen median (D-033).

    The four new direct forecasts are moved by the smallest possible amount (L2 projection) onto
    q20 ≤ q33 ≤ q50 ≤ q67 ≤ q80 with q50 held fixed, then floored at 0. With q50 fixed the problem
    splits in two bounded isotonic regressions, whose solution is the pooled pair clipped at q50.
    The frozen median is returned unchanged.
    """
    q20, q33, q50, q67, q80 = (np.asarray(a, np.float64) for a in (q20, q33, q50, q67, q80))
    bound = np.maximum(q50, 0.0)
    m = (q20 + q33) / 2
    cross = q20 > q33
    lo1, lo2 = np.where(cross, m, q20), np.where(cross, m, q33)
    m = (q67 + q80) / 2
    cross = q67 > q80
    hi1, hi2 = np.where(cross, m, q67), np.where(cross, m, q80)
    return (np.maximum(np.minimum(lo1, bound), 0.0), np.maximum(np.minimum(lo2, bound), 0.0), q50,
            np.maximum(hi1, bound), np.maximum(hi2, bound))


def coverage(y, q_pred) -> float:
    """Empirical coverage: share of observations at or below the quantile forecast."""
    return float(np.mean(np.asarray(y) <= np.asarray(q_pred)))
