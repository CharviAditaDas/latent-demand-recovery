"""Chronological split (owner decision D-001) and the source-defined operating window.

All boundaries are expressed as day indices relative to the first date of train.parquet and
are validated against the real dates in the data: nothing is hard-coded to calendar dates.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta

TRAIN_DAYS = 56
VALIDATION_DAYS = 14
INTERNAL_TEST_DAYS = 20
TRAIN_FILE_DAYS = TRAIN_DAYS + VALIDATION_DAYS + INTERNAL_TEST_DAYS  # 90
EXTERNAL_DAYS = 7

WINDOW_START = 6  # 06:00
WINDOW_END = 21  # 21:59 (inclusive index)

SEGMENTS = ("TRAIN", "VALIDATION", "INTERNAL_TEST", "EXTERNAL")


@dataclass(frozen=True)
class Split:
    date0: date
    train: tuple[int, int]
    validation: tuple[int, int]
    internal_test: tuple[int, int]
    external: tuple[int, int]

    def segment(self, day_idx: int) -> str:
        for name, (a, b) in zip(SEGMENTS, (self.train, self.validation, self.internal_test, self.external)):
            if a <= day_idx <= b:
                return name
        raise ValueError(f"day index {day_idx} outside the dataset")

    def dates(self) -> dict:
        def d(i):
            return (self.date0 + timedelta(days=i)).isoformat()

        return {
            name: {"first_day_idx": a, "last_day_idx": b, "first_date": d(a), "last_date": d(b), "n_days": b - a + 1}
            for name, (a, b) in zip(SEGMENTS, (self.train, self.validation, self.internal_test, self.external))
        }

    def as_dict(self) -> dict:
        out = asdict(self)
        out["date0"] = self.date0.isoformat()
        out["segments"] = self.dates()
        return out


def derive_split(train_dates: list[date], eval_dates: list[date]) -> Split:
    """Build the split from the actual dates and verify the structural assumptions."""
    tr = sorted(set(train_dates))
    ev = sorted(set(eval_dates))
    if len(tr) != TRAIN_FILE_DAYS:
        raise ValueError(f"train.parquet has {len(tr)} distinct dates; the split requires {TRAIN_FILE_DAYS}")
    if len(ev) != EXTERNAL_DAYS:
        raise ValueError(f"eval.parquet has {len(ev)} distinct dates; the split requires {EXTERNAL_DAYS}")
    date0 = tr[0]
    for i, d in enumerate(tr + ev):
        if d != date0 + timedelta(days=i):
            raise ValueError(f"dates are not contiguous at position {i}: {d}")
    t0, t1 = 0, TRAIN_DAYS - 1
    v0, v1 = t1 + 1, t1 + VALIDATION_DAYS
    i0, i1 = v1 + 1, v1 + INTERNAL_TEST_DAYS
    e0, e1 = i1 + 1, i1 + EXTERNAL_DAYS
    return Split(date0, (t0, t1), (v0, v1), (i0, i1), (e0, e1))


def split_from_data(train_path, eval_path) -> Split:
    import polars as pl

    def dates(p):
        return pl.scan_parquet(p).select("dt").unique().collect()["dt"].str.to_date("%Y-%m-%d").to_list()

    return derive_split(dates(train_path), dates(eval_path))


def complete_origins(first_target_day: int, last_target_day: int, horizon: int = 7, min_origin: int = 27) -> list[int]:
    """Origins T with every target T+1..T+horizon inside [first_target_day, last_target_day]."""
    return [t for t in range(max(first_target_day - 1, min_origin), last_target_day - horizon + 1)]
