"""Direct multi-horizon LightGBM quantile models (methodology v2 §11).

The fixed hyperparameters are identical for the raw and recovered pipelines, with no tuning and
no early stopping. Crossing quantiles are fixed by a minimum-change (L2 isotonic) projection.
"""

from __future__ import annotations

import numpy as np

from ldr.forecasting import features as FF

DISPLAY_QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)  # owner grid
CR_QUANTILES = (0.20, 0.3333, 0.6667, 0.80)  # D-021: direct models for Newsvendor CRs (CR 0.50 uses q0.50)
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


def train_one(X: np.ndarray, y: np.ndarray, q: float, h: int):
    import lightgbm as lgb

    params = {**PARAMS, "alpha": q, "seed": seed_for(q, h)}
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
