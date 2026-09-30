"""Leakage-safe daily forecast features (methodology v2 §4, §11).

Features for origin T use only days ≤ T, except the target day's calendar (day of week and
holiday flag), which is known in advance. Future discount, activity and weather are never used.
Both pipelines use exactly this builder; only ``signal`` differs.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LAGS = (0, 1, 2, 3, 4, 5, 6, 13, 20, 27)
MIN_HISTORY = 28  # first usable origin = day 27
FEATURES = (
    *[f"lag_{k}" for k in LAGS],
    "roll_mean_7", "roll_mean_14", "roll_mean_28", "roll_std_7",
    "so_share_T", "so_share_mean_7", "so_share_mean_28", "observable_share_28",
    "discount_T", "discount_mean_7", "activity_T", "activity_share_7",
    "target_dow", "target_holiday",
    "city", "category", "store", "product",
)
CATEGORICAL = ("city", "category", "store", "product")


@dataclass
class ForecastInputs:
    """Series-by-day arrays shared by both pipelines (everything except the demand signal)."""

    so_hours: np.ndarray  # (N, D) stockout hours in 06:00-21:59
    observable: np.ndarray  # (N, D) bool
    discount: np.ndarray
    activity: np.ndarray
    holiday: np.ndarray
    dow: np.ndarray  # (D,)
    city: np.ndarray
    category: np.ndarray
    store: np.ndarray
    product: np.ndarray

    @classmethod
    def from_cube(cls, cube, window_so: np.ndarray) -> ForecastInputs:
        return cls(
            so_hours=window_so.sum(2).astype(np.float32), observable=~window_so.any(2),
            discount=cube.discount, activity=cube.activity_flag, holiday=cube.holiday_flag, dow=cube.dow,
            city=cube.city_id, category=cube.first_category_id, store=cube.store_id, product=cube.product_id,
        )


def _window_mean(a: np.ndarray, T: int, n: int) -> np.ndarray:
    return a[:, T - n + 1 : T + 1].mean(1)


def build(signal: np.ndarray, inp: ForecastInputs, origins, h: int) -> np.ndarray:
    """Feature matrix, rows ordered (origin-major, then series)."""
    N = signal.shape[0]
    blocks = []
    for T in origins:
        if T < MIN_HISTORY - 1:
            raise ValueError(f"origin {T} has less than {MIN_HISTORY} days of history")
        cols = [signal[:, T - k] for k in LAGS]
        cols += [_window_mean(signal, T, 7), _window_mean(signal, T, 14), _window_mean(signal, T, 28),
                 signal[:, T - 6 : T + 1].std(1)]
        so = inp.so_hours / 16.0
        cols += [so[:, T], _window_mean(so, T, 7), _window_mean(so, T, 28), _window_mean(inp.observable.astype(np.float32), T, 28)]
        cols += [inp.discount[:, T], _window_mean(inp.discount, T, 7), inp.activity[:, T], _window_mean(inp.activity, T, 7)]
        tgt = T + h
        dow_t = inp.dow[tgt] if tgt < len(inp.dow) else (inp.dow[-1] + (tgt - len(inp.dow) + 1)) % 7
        hol_t = inp.holiday[:, tgt] if tgt < inp.holiday.shape[1] else np.full(N, np.nan, np.float32)
        cols += [np.full(N, dow_t, np.float32), hol_t]
        cols += [inp.city, inp.category, inp.store, inp.product]
        blocks.append(np.column_stack([np.asarray(c, np.float32) for c in cols]))
    return np.concatenate(blocks, 0)


def targets(signal: np.ndarray, origins, h: int) -> np.ndarray:
    return np.concatenate([signal[:, T + h] for T in origins]).astype(np.float64)
