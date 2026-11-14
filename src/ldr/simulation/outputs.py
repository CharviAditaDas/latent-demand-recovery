"""Daily ordering and inventory tables derived from simulation results (final phase).

Every daily order is a deterministic function of the committed daily policy inputs (realized
demand and the order-up-to level of each decision day), so these tables can be regenerated for any
cell without the raw dataset or the trained models (``scripts/export_daily_trajectories.py``).
"""

from __future__ import annotations

import numpy as np
import polars as pl

from ldr.simulation.simulator import SimResult

PIPELINES = ("raw", "recovered")
DAILY_FIELDS = (("order_up_to", "order_up_to"), ("inventory_position", "inventory_position"), ("order", "orders"), ("received", "received"),
                ("sales", "sales"), ("lost", "lost"), ("spoilage", "spoilage"), ("end_on_hand", "end_on_hand"))


def daily_trajectories(res: dict[str, SimResult], keys: dict, w0: int, ratio: float, shelf_life: int, scenario_id: str | None = None) -> pl.DataFrame:
    """Every daily decision and inventory state of every series for one cell, both policies side by side.

    One row per store-SKU and day. ``order_up_to_*`` is the Newsvendor target (the selected forecast
    quantile for the next day), ``inventory_position_*`` the position at decision time and
    ``order_*`` the order placed at the end of that day, which arrives the next morning.
    """
    n, T = res["raw"].demand.shape
    burn = res["raw"].burn_in
    d = {"store_id": np.repeat(np.asarray(keys["store_id"]), T).astype(np.int32), "product_id": np.repeat(np.asarray(keys["product_id"]), T).astype(np.int32),
         "day": np.tile(np.arange(w0, w0 + T), n).astype(np.int16), "cost_ratio": np.full(n * T, ratio, np.float32),
         "shelf_life": np.full(n * T, shelf_life, np.int8), "scored": np.tile(np.arange(T) >= burn, n),
         "demand": res["raw"].demand.ravel().astype(np.float32)}
    for p in PIPELINES:
        for name, attr in DAILY_FIELDS:
            d[f"{name}_{p}"] = getattr(res[p], attr).ravel().astype(np.float32)
    df = pl.DataFrame(d)
    return df if scenario_id is None else df.select(pl.lit(scenario_id).alias("scenario_id"), pl.all())


def daily_portfolio(res: dict[str, SimResult], scenario_id: str, w0: int) -> list[dict]:
    """Portfolio totals per simulated day and pipeline (all series pooled)."""
    rows = []
    T = res["raw"].demand.shape[1]
    for p in PIPELINES:
        r = res[p]
        for t in range(T):
            rows.append({"scenario_id": scenario_id, "pipeline": p, "day": w0 + t, "scored": t >= r.burn_in, "demand": float(r.demand[:, t].sum()),
                         "order_up_to": float(np.nansum(r.order_up_to[:, t])), "inventory_position": float(r.inventory_position[:, t].sum()),
                         "orders": float(r.orders[:, t].sum()), "received": float(r.received[:, t].sum()), "sales": float(r.sales[:, t].sum()),
                         "lost": float(r.lost[:, t].sum()), "spoilage": float(r.spoilage[:, t].sum()), "end_on_hand": float(r.end_on_hand[:, t].sum())})
    return rows
