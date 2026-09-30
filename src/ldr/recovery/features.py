"""Hourly recovery features for the 06:00–21:59 window (methodology v2 §7).

Information rule (A-021):
- Parameters (profiles, day-of-week factors, series means) are fitted on TRAIN days only.
- Features for day t use only days ≤ t: the previous days, plus the same day's in-stock hours.
- The target hour never enters its own feature (leave-one-out level ratio).

Arrays are shaped (N series, D days, W = 16 window hours).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ldr.data.cube import Cube
from ldr.data.splits import TRAIN_DAYS, WINDOW_END, WINDOW_START

W = WINDOW_END - WINDOW_START + 1
WSL = slice(WINDOW_START, WINDOW_END + 1)
PROFILE_SHRINK = 5.0
DOW_SHRINK = 3.0

FEATURES = (
    "hour", "dow", "holiday", "discount", "discount_zero", "activity", "precpt", "temperature", "humidity", "wind",
    "city", "category", "profile", "series_mean_daily", "prev_day_same_hour", "same_hour_mean7",
    "prev_day_stockout_hours", "loo_level_ratio", "n_other_instock",
)
CATEGORICAL = ("city", "category")


def window(cube: Cube) -> tuple[np.ndarray, np.ndarray]:
    """(sales, stockout) for window hours, as float32 and bool copies."""
    return cube.sales[:, :, WSL].astype(np.float32), cube.status[:, :, WSL] == 1


@dataclass
class Profiles:
    """TRAIN-fitted seasonal parameters (never refitted on masked, validation or test data)."""

    profile: np.ndarray  # (N, W) shrunk mean in-stock sales by hour
    dow_factor: np.ndarray  # (N, 7)
    series_mean_daily: np.ndarray  # (N,)

    def expected(self, dow: np.ndarray) -> np.ndarray:
        """Seasonal expectation P_i(h)·F_i(dow(d)) → (N, D, W)."""
        return self.profile[:, None, :] * self.dow_factor[:, dow][:, :, None]


def fit_profiles(cube: Cube, train_days: int = TRAIN_DAYS) -> Profiles:
    y, so = window(cube)
    y, so = y[:, :train_days], so[:, :train_days]
    inst = ~so
    n_ih = inst.sum(1).astype(np.float64)  # (N, W)
    s_ih = np.where(inst, y, 0).sum(1).astype(np.float64)
    cat = cube.first_category_id
    cat_p = np.zeros_like(s_ih)
    for c in np.unique(cat):
        m = cat == c
        cat_p[m] = s_ih[m].sum(0) / np.maximum(n_ih[m].sum(0), 1)
    profile = (s_ih + PROFILE_SHRINK * cat_p) / (n_ih + PROFILE_SHRINK)

    obs_day = ~so.any(2)  # observable TRAIN days (window rule)
    sale = cube.sale_amount[:, :train_days].astype(np.float64)
    dow = cube.dow[:train_days]
    overall = np.array([sale[i, obs_day[i]].mean() if obs_day[i].any() else sale[i].mean() for i in range(cube.n)])
    F = np.ones((cube.n, 7))
    for k in range(7):
        m = (dow == k)[None, :] & obs_day
        n_k = m.sum(1)
        mean_k = np.where(n_k > 0, np.where(m, sale, 0).sum(1) / np.maximum(n_k, 1), 0)
        raw = np.where(overall > 0, mean_k / np.where(overall > 0, overall, 1), 1.0)
        F[:, k] = (n_k * raw + DOW_SHRINK * 1.0) / (n_k + DOW_SHRINK)
    return Profiles(profile.astype(np.float32), F.astype(np.float32), overall.astype(np.float32))


def _loo_ratio(y: np.ndarray, so: np.ndarray, exp: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    inst = ~so
    y = y.astype(np.float64)  # float64 avoids cancellation error in the leave-one-out subtraction
    exp = exp.astype(np.float64)
    num_t = np.where(inst, y, 0).sum(2, keepdims=True)
    den_t = np.where(inst, exp, 0).sum(2, keepdims=True)
    n_t = inst.sum(2, keepdims=True)
    num = num_t - np.where(inst, y, 0)
    den = den_t - np.where(inst, exp, 0)
    n_other = (n_t - inst).astype(np.float32)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where((den > 1e-9) & (n_other >= 1), num / den, np.nan)
    return r.astype(np.float32), n_other


def _shift_days(a: np.ndarray, k: int = 1, fill=np.nan) -> np.ndarray:
    out = np.full_like(a, fill, dtype=np.float32)
    out[:, k:] = a[:, :-k]
    return out


def feature_arrays(cube: Cube, prof: Profiles, y: np.ndarray, so: np.ndarray):
    """Yield (name, full (N, D, W) float32 array) one at a time to keep peak memory low."""
    N, D, _ = y.shape
    dow = cube.dow[:D]

    def daily(a):
        return np.broadcast_to(a[:, :D, None], (N, D, W)).astype(np.float32)

    inst = ~so
    yi = np.where(inst, y, np.nan).astype(np.float32)
    yield "hour", np.broadcast_to(np.arange(W, dtype=np.float32)[None, None, :] + WINDOW_START, (N, D, W))
    yield "dow", np.broadcast_to(dow[None, :, None].astype(np.float32), (N, D, W))
    yield "holiday", daily(cube.holiday_flag)
    yield "discount", daily(cube.discount)
    yield "discount_zero", daily((cube.discount <= 0).astype(np.float32))
    yield "activity", daily(cube.activity_flag)
    yield "precpt", daily(cube.precpt)
    yield "temperature", daily(cube.avg_temperature)
    yield "humidity", daily(cube.avg_humidity)
    yield "wind", daily(cube.avg_wind_level)
    yield "city", np.broadcast_to(cube.city_id[:, None, None].astype(np.float32), (N, D, W))
    yield "category", np.broadcast_to(cube.first_category_id[:, None, None].astype(np.float32), (N, D, W))
    yield "profile", np.broadcast_to(prof.profile[:, None, :], (N, D, W))
    yield "series_mean_daily", np.broadcast_to(prof.series_mean_daily[:, None, None], (N, D, W))
    yield "prev_day_same_hour", _shift_days(yi)
    cs = np.concatenate([np.zeros((N, 1, W), np.float64), np.cumsum(np.nan_to_num(yi), 1)], 1)
    cn = np.concatenate([np.zeros((N, 1, W), np.float64), np.cumsum(inst, 1)], 1)
    idx = np.arange(D)
    lo = np.maximum(idx - 7, 0)
    s7 = cs[:, idx] - cs[:, lo]
    n7 = cn[:, idx] - cn[:, lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        yield "same_hour_mean7", np.where(n7 > 0, s7 / n7, np.nan).astype(np.float32)
    yield "prev_day_stockout_hours", np.broadcast_to(_shift_days(so.sum(2).astype(np.float32))[:, :, None], (N, D, W))
    r, n_other = _loo_ratio(y, so, prof.expected(dow))
    yield "loo_level_ratio", r
    yield "n_other_instock", n_other


def matrix(cube: Cube, prof: Profiles, y: np.ndarray, so: np.ndarray, select: np.ndarray) -> np.ndarray:
    """Feature matrix (rows = True cells of ``select`` in C order) with columns = FEATURES."""
    rows = int(select.sum())
    X = np.empty((rows, len(FEATURES)), np.float32)
    for j, (name, arr) in enumerate(feature_arrays(cube, prof, y, so)):
        assert name == FEATURES[j]
        X[:, j] = arr[select]
    return X
