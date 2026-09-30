"""Dense hourly cube for the frozen cohort: (series, day, hour) arrays.

Every cohort series is complete (97 contiguous days, D-020), so a dense reshape is exact; this is
asserted. The cube is a derived working file cached in ``<dataset_dir>/_work/`` (inside the
authorized dataset folder) and is never committed.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np
import polars as pl

N_DAYS = 97
HOURS = 24
DAILY_COLS = ("sale_amount", "discount", "activity_flag", "holiday_flag", "precpt", "avg_temperature",
              "avg_humidity", "avg_wind_level", "stock_hour6_22_cnt")


@dataclass
class Cube:
    store_id: np.ndarray
    product_id: np.ndarray
    city_id: np.ndarray
    management_group_id: np.ndarray
    first_category_id: np.ndarray
    second_category_id: np.ndarray
    third_category_id: np.ndarray
    volume_tier: np.ndarray
    stockout_tier: np.ndarray
    sales: np.ndarray  # (N, D, 24) float32
    status: np.ndarray  # (N, D, 24) int8, 1 = out of stock
    sale_amount: np.ndarray  # (N, D) float32
    discount: np.ndarray
    activity_flag: np.ndarray
    holiday_flag: np.ndarray
    precpt: np.ndarray
    avg_temperature: np.ndarray
    avg_humidity: np.ndarray
    avg_wind_level: np.ndarray
    stock_hour6_22_cnt: np.ndarray
    dow: np.ndarray  # (D,) 0 = Monday

    @property
    def n(self) -> int:
        return len(self.store_id)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **{f.name: getattr(self, f.name) for f in fields(self)})

    @classmethod
    def load(cls, path: Path) -> Cube:
        z = np.load(path, allow_pickle=True)
        return cls(**{f.name: z[f.name] for f in fields(cls)})

    def subset(self, idx: np.ndarray) -> Cube:
        kw = {}
        for f in fields(self):
            v = getattr(self, f.name)
            kw[f.name] = v if f.name == "dow" else v[idx]
        return Cube(**kw)


def build_cube(train_path: Path, eval_path: Path, members: pl.DataFrame) -> Cube:
    keys = members.select("store_id", "product_id")
    cols = ["store_id", "product_id", "dt", "hours_sale", "hours_stock_status", *DAILY_COLS]
    df = pl.concat([
        pl.scan_parquet(train_path).select(cols).join(keys.lazy(), on=["store_id", "product_id"]),
        pl.scan_parquet(eval_path).select(cols).join(keys.lazy(), on=["store_id", "product_id"]),
    ]).collect().sort("store_id", "product_id", "dt")
    n = members.height
    if df.height != n * N_DAYS:
        raise ValueError(f"expected {n * N_DAYS} rows for {n} complete series, got {df.height}")
    meta = members.sort("store_id", "product_id")
    first = df.group_by("store_id", "product_id", maintain_order=True).agg(pl.col("dt").min(), pl.col("dt").n_unique().alias("nd"))
    assert (first["nd"] == N_DAYS).all() and first.select("store_id", "product_id").equals(meta.select("store_id", "product_id"))
    sales = df["hours_sale"].list.to_array(HOURS).to_numpy().astype(np.float32).reshape(n, N_DAYS, HOURS)
    status = df["hours_stock_status"].cast(pl.List(pl.Int8)).list.to_array(HOURS).to_numpy().astype(np.int8).reshape(n, N_DAYS, HOURS)
    daily = {c: df[c].to_numpy().astype(np.float32).reshape(n, N_DAYS) for c in DAILY_COLS}
    dates = df["dt"][:N_DAYS].str.to_date("%Y-%m-%d")
    return Cube(
        store_id=meta["store_id"].to_numpy(), product_id=meta["product_id"].to_numpy(),
        city_id=meta["city_id"].to_numpy(), management_group_id=meta["management_group_id"].to_numpy(),
        first_category_id=meta["first_category_id"].to_numpy(), second_category_id=meta["second_category_id"].to_numpy(),
        third_category_id=meta["third_category_id"].to_numpy(),
        volume_tier=meta["volume_tier"].to_numpy().astype(str), stockout_tier=meta["stockout_tier"].to_numpy().astype(str),
        sales=sales, status=status, dow=dates.dt.weekday().to_numpy().astype(np.int8) - 1, **daily,
    )


def work_dir() -> Path:
    from ldr.utils.config import load_config
    from ldr.utils.paths import dataset_dir

    return dataset_dir(load_config("data").get("local_dataset_dir")) / "_work"


def load_cohort_cube(rebuild: bool = False) -> Cube:
    """Load (or build once) the cohort cube for the frozen cohort."""
    import json

    from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR

    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    path = work_dir() / f"cube_{cm['cohort_id']}.npz"
    if path.exists() and not rebuild:
        return Cube.load(path)
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    ddir = work_dir().parent
    files = {f["split"]: ddir / f["local_filename"] for f in manifest["files"]}
    members = pl.read_csv(ARTIFACTS_DIR / "cohort" / "cohort_members.csv")
    cube = build_cube(files["train"], files["eval"], members)
    cube.save(path)
    return cube
