"""Regenerate the daily ordering and inventory trajectories of any Regime B cell (lead time 1).

Usage:
    python scripts/export_daily_trajectories.py --out trajectories.parquet                 # the full primary grid, both windows
    python scripts/export_daily_trajectories.py --window external --cost-ratio 2 --shelf-life 5 --out cell.parquet

Needs only committed artifacts (``artifacts/simulation/whatif_inputs.parquet``): neither the raw
dataset nor the trained models. Every row is an exact replay of the research simulation, because a
daily order is a deterministic function of the realized demand and the order-up-to level of each
decision day. The full grid is about 3.4 million rows (roughly 73 MB), which is why it is exported
on demand and not committed.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import polars as pl

from ldr.inventory.policy import COST_RATIOS
from ldr.simulation.outputs import daily_trajectories
from ldr.simulation.simulator import simulate
from ldr.utils.paths import ARTIFACTS_DIR

WINDOWS = {"internal": (70, 89), "external": (83, 96)}
SHELF_LIVES = (1, 3, 5, 7)
PIPELINES = ("raw", "recovered")


def load_inputs(path: Path | None = None) -> tuple[dict, np.ndarray, dict]:
    """Daily policy inputs as (keys, demand[N, days 70-96], {(pipeline, ratio): up_to[N, days]})."""
    wi = pl.read_parquet(path or ARTIFACTS_DIR / "simulation" / "whatif_inputs.parquet").sort("store_id", "product_id", "day")
    days = wi["day"].unique().sort().to_numpy()
    n = wi.height // len(days)
    assert wi.height == n * len(days) and days[0] == 70 and days[-1] == 96, "daily policy inputs must cover days 70-96 for every series"
    keys = {"store_id": wi["store_id"].to_numpy().reshape(n, -1)[:, 0], "product_id": wi["product_id"].to_numpy().reshape(n, -1)[:, 0]}
    demand = wi["demand_eval"].to_numpy().reshape(n, -1).astype(np.float64)
    up = {(p, r): wi[f"up_to_{p}_R{r}"].to_numpy().reshape(n, -1).astype(np.float64) for p in PIPELINES for r in COST_RATIOS}
    return keys, demand, up


def replay(demand: np.ndarray, up: dict, window: str, ratio: float, shelf_life: int) -> dict:
    """Both policies on the same demand for one cell (identical to the research run)."""
    w0, w1 = WINDOWS[window]
    sl = slice(w0 - 70, w1 - 70 + 1)
    return {p: simulate(demand[:, sl], up_to_next=up[(p, ratio)][:, sl], shelf_life=shelf_life, lead_time=1) for p in PIPELINES}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--window", choices=[*WINDOWS, "both"], default="both")
    ap.add_argument("--cost-ratio", type=float, action="append", choices=COST_RATIOS, help="repeatable; default: all five")
    ap.add_argument("--shelf-life", type=int, action="append", choices=SHELF_LIVES, help="repeatable; default: all four")
    ap.add_argument("--out", type=Path, required=True, help="output parquet file")
    args = ap.parse_args()
    keys, demand, up = load_inputs()
    frames = []
    for window in (WINDOWS if args.window == "both" else [args.window]):
        for ratio in args.cost_ratio or COST_RATIOS:
            for S in args.shelf_life or SHELF_LIVES:
                res = replay(demand, up, window, ratio, S)
                frames.append(daily_trajectories(res, keys, WINDOWS[window][0], ratio, S, f"B-{window}-NONE-R{ratio}-S{S}-L1"))
    out = pl.concat(frames)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.write_parquet(args.out, compression="zstd", compression_level=9)
    print(f"{out.height:,} rows, {out['scenario_id'].n_unique()} cells -> {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
