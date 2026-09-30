"""What-if order simulator for one store-SKU. It reuses the validated research simulator (no re-implementation).

Setting: Regime B external window (days 83–96), L = 1, 7-day burn-in, zero initial state. The
decision at the end of day 89 (arriving day 90) can be overridden by the manager, and every other
day follows the policy. Consequences are measured on the scored days 90–96.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ldr.economics.value import ntc
from ldr.simulation.simulator import simulate

W0, W1, DECISION_DAY = 83, 96, 89
RATIO_COL = {0.25: "r025", 0.5: "r05", 1.0: "r1", 2.0: "r2", 4.0: "r4"}


def run(wi: pd.DataFrame, pipeline: str, ratio: float, shelf_life: int, override: float | None = None) -> dict:
    wi = wi.sort_values("day")
    assert wi.day.min() == W0 and wi.day.max() == W1, "what-if inputs must cover days 83-96"
    demand = wi.demand_eval.to_numpy(float)[None, :]
    up = wi[f"up_to_{pipeline}_{RATIO_COL[ratio]}"].to_numpy(float)[None, :]
    ov = np.full_like(up, np.nan)
    if override is not None:
        ov[0, DECISION_DAY - W0] = override
    r = simulate(demand, up_to_next=up, shelf_life=shelf_life, lead_time=1, order_override=ov)
    t = {k: float(v[0]) for k, v in r.totals().items()}
    t["fill_rate"] = t["sales"] / t["demand"] if t["demand"] > 0 else float("nan")
    t["spoilage_rate"] = t["spoilage"] / t["received"] if t["received"] > 0 else float("nan")
    t["ntc"] = float(ntc(t["lost"], t["spoilage"], ratio))
    t["recommended_order"] = float(r.orders[0, DECISION_DAY - W0]) if override is None else None
    traj = pd.DataFrame({
        "day": wi.day.to_numpy(), "demand": r.demand[0], "received": r.received[0], "sales": r.sales[0], "lost": r.lost[0],
        "spoilage": r.spoilage[0], "end_on_hand": r.end_on_hand[0], "order_placed": r.orders[0], "scored": wi.day.to_numpy() >= W0 + 7,
    })
    return {"totals": t, "trajectory": traj, "on_hand_at_decision": float(r.end_on_hand[0, DECISION_DAY - W0]), "raw": r}


def compare(wi: pd.DataFrame, pipeline: str, ratio: float, shelf_life: int, override: float) -> dict:
    base = run(wi, pipeline, ratio, shelf_life)
    alt = run(wi, pipeline, ratio, shelf_life, override)
    delta = {k: alt["totals"][k] - base["totals"][k] for k in ("lost", "spoilage", "fill_rate", "ntc", "sales")}
    return {"recommended": base, "override": alt, "delta": delta, "recommended_order": base["totals"]["recommended_order"]}
