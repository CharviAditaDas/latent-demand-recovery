"""Controlled masking from an empirical natural-stockout episode library (methodology v2 §8).

- Library: maximal runs of stockout hours within 06:00–21:59 on TRAIN+VALIDATION days, never test days.
- Strata: VolumeTier×City×Category → VolumeTier×Category → VolumeTier → global.
  A level is used only when it holds at least ``MIN_EPISODES`` library episodes.
- Generator: a two-state Markov chain per series gives the day state, reproducing incidence and
  day-to-day clustering. Each masked day then receives k episodes (empirical k), and each
  episode gets a joint (start, duration) draw, reproducing timing, duration and intensity.
- Only observable days are masked. The masked input is sales = 0 and stockout = 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ldr.data.cube import Cube
from ldr.recovery.features import W, window

LIBRARY_LAST_DAY = 69
MIN_EPISODES = 30
LEVELS = ("volume_tier|city|category", "volume_tier|category", "volume_tier", "global")


def _runs_rows(mask2d: np.ndarray):
    """Run starts/lengths within each row of a (R, W) bool array → (row, start, length)."""
    padded = np.concatenate([np.zeros((mask2d.shape[0], 1), bool), mask2d, np.zeros((mask2d.shape[0], 1), bool)], 1)
    d = np.diff(padded.astype(np.int8), axis=1)
    r1, s = np.nonzero(d == 1)
    r2, e = np.nonzero(d == -1)
    return r1, s, e - s


@dataclass
class Stratum:
    key: str
    level: str
    starts: np.ndarray
    lengths: np.ndarray
    incidence: float
    persistence: float
    k_values: np.ndarray
    k_probs: np.ndarray


@dataclass
class EpisodeLibrary:
    strata: dict = field(default_factory=dict)
    series_stratum: np.ndarray = None  # (N,) key into strata
    fallback_counts: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)

    @classmethod
    def build(cls, cube: Cube, last_day: int = LIBRARY_LAST_DAY, min_episodes: int = MIN_EPISODES) -> EpisodeLibrary:
        _, so = window(cube)
        so = so[:, : last_day + 1]
        N, D, _ = so.shape
        rows, st, ln = _runs_rows(so.reshape(N * D, W))
        ser = rows // D
        day_so = so.any(2)
        prev, cur = day_so[:, :-1], day_so[:, 1:]
        k_per_day = np.bincount(rows, minlength=N * D).reshape(N, D)
        keys = {
            LEVELS[0]: np.char.add(np.char.add(cube.volume_tier.astype(str), "|" + cube.city_id.astype(str)), "|" + cube.first_category_id.astype(str)),
            LEVELS[1]: np.char.add(cube.volume_tier.astype(str), "|" + cube.first_category_id.astype(str)),
            LEVELS[2]: cube.volume_tier.astype(str),
            LEVELS[3]: np.full(N, "all"),
        }
        lib = cls()
        chosen = np.empty(N, dtype=object)
        ep_count = {lv: {} for lv in LEVELS}
        for lv in LEVELS:
            u, inv = np.unique(keys[lv], return_inverse=True)
            cnt = np.bincount(inv[ser], minlength=len(u))
            ep_count[lv] = dict(zip(u, cnt))
        for i in range(N):
            for lv in LEVELS:
                if ep_count[lv][keys[lv][i]] >= min_episodes or lv == "global":
                    chosen[i] = f"{lv}::{keys[lv][i]}"
                    break
        lib.series_stratum = chosen
        for key in np.unique(chosen):
            lv, _, _ = key.partition("::")
            members = np.flatnonzero(keys[lv] == key.split("::", 1)[1])
            em = np.isin(ser, members)
            ds = day_so[members]
            p = float(ds.mean())
            denom = prev[members].sum()
            pers = float((prev[members] & cur[members]).sum() / denom) if denom else p
            kv = k_per_day[members][ds]
            vals, cnts = np.unique(kv, return_counts=True)
            lib.strata[key] = Stratum(key, lv, st[em].astype(np.int16), ln[em].astype(np.int16), p, pers, vals, cnts / cnts.sum())
        lib.fallback_counts = {lv: int(sum(1 for k in chosen if k.startswith(lv + "::"))) for lv in LEVELS}
        dur = np.bincount(ln, minlength=W + 1)[1:]
        lib.summary = {
            "library_days": [0, last_day], "n_episodes": int(len(ln)), "n_strata": len(lib.strata),
            "series_per_level": lib.fallback_counts, "duration_share": (dur / dur.sum()).round(4).tolist(),
            "start_hour_share": (np.bincount(st, minlength=W) / len(st)).round(4).tolist(),
            "day_incidence": float(day_so.mean()), "day_persistence": float((prev & cur).sum() / max(prev.sum(), 1)),
        }
        return lib

    def generate(self, eligible: np.ndarray, days: np.ndarray, seed: int, incidence_override: float | None = None) -> np.ndarray:
        """Mask (N, D, W): True = hour hidden. Only ``eligible`` (N, D) cells on ``days`` can be masked."""
        rng = np.random.default_rng(seed)
        N, D = eligible.shape
        mask = np.zeros((N, D, W), bool)
        p = np.array([self.strata[k].incidence for k in self.series_stratum]) if incidence_override is None \
            else np.full(N, incidence_override)
        pers = np.array([self.strata[k].persistence for k in self.series_stratum])
        pers = np.maximum(pers, p) if incidence_override is not None else pers
        p01 = np.clip(p * (1 - pers) / np.maximum(1 - p, 1e-9), 0, 1)
        state = np.zeros((N, D), bool)
        days = np.asarray(days)
        state[:, days[0]] = rng.random(N) < p
        for a, b in zip(days[:-1], days[1:]):
            prob = np.where(state[:, a], pers, p01)
            state[:, b] = rng.random(N) < prob
        target = state & eligible
        for key in np.unique(self.series_stratum):
            s = self.strata[key]
            ii, dd = np.nonzero(target & (self.series_stratum == key)[:, None])
            if not len(ii):
                continue
            k = rng.choice(s.k_values, size=len(ii), p=s.k_probs)
            rep_i, rep_d = np.repeat(ii, k), np.repeat(dd, k)
            pick = rng.integers(0, len(s.starts), size=len(rep_i))
            st, ln = s.starts[pick], s.lengths[pick]
            for off in range(W):
                on = off < ln
                h = st[on] + off
                ok = h < W
                mask[rep_i[on][ok], rep_d[on][ok], h[ok]] = True
        return mask


def apply_mask(y: np.ndarray, so: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Masked model input: sales 0 and stockout 1 on masked hours. The truth stays in the caller's ``y``."""
    ym = np.where(mask, 0.0, y).astype(np.float32)
    return ym, so | mask
