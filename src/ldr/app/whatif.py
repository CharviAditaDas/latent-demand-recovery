"""What-if order simulator for one store-SKU. It reuses the validated research simulator (no re-implementation).

Setting: Regime B, L = 1, 7-day burn-in, zero initial state, on either evaluation window
(external holdout: days 83–96, scored 90–96; internal test: days 70–89, scored 77–89). A new order
is decided at the end of every day. On the external window the decision at the end of day 89
(arriving day 90) can be overridden by the manager, and every other day follows the policy.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ldr.economics.value import ntc
from ldr.inventory.policy import critical_ratio, quantile_name
from ldr.simulation.simulator import BURN_IN, simulate

WINDOWS = {"external": (83, 96), "internal": (70, 89)}
W0, W1, DECISION_DAY = 83, 96, 89
RATIO_COL = {0.25: "r025", 0.5: "r05", 1.0: "r1", 2.0: "r2", 4.0: "r4"}


def window_inputs(wi: pd.DataFrame, window: str = "external") -> pd.DataFrame:
    """Daily policy inputs of one store-SKU restricted to an evaluation window, in day order."""
    w0, w1 = WINDOWS[window]
    return wi[(wi.day >= w0) & (wi.day <= w1)].sort_values("day")


def covers(wi: pd.DataFrame, window: str = "external") -> bool:
    w0, w1 = WINDOWS[window]
    return len(window_inputs(wi, window)) == w1 - w0 + 1


def run(wi: pd.DataFrame, pipeline: str, ratio: float, shelf_life: int, override: float | None = None, window: str = "external") -> dict:
    w0, w1 = WINDOWS[window]
    wi = window_inputs(wi, window)
    assert len(wi) == w1 - w0 + 1 and wi.day.min() == w0 and wi.day.max() == w1, f"what-if inputs must cover days {w0}-{w1}"
    demand = wi.demand_eval.to_numpy(float)[None, :]
    up = wi[f"up_to_{pipeline}_{RATIO_COL[ratio]}"].to_numpy(float)[None, :]
    ov = np.full_like(up, np.nan)
    if override is not None:
        assert window == "external", "the manager override applies to the day-89 decision of the external window"
        ov[0, DECISION_DAY - w0] = override
    r = simulate(demand, up_to_next=up, shelf_life=shelf_life, lead_time=1, order_override=ov)
    t = {k: float(v[0]) for k, v in r.totals().items()}
    t["fill_rate"] = t["sales"] / t["demand"] if t["demand"] > 0 else float("nan")
    t["spoilage_rate"] = t["spoilage"] / t["received"] if t["received"] > 0 else float("nan")
    t["ntc"] = float(ntc(t["lost"], t["spoilage"], ratio))  # mismatch cost (NTC numerator)
    t["ntc_normalized"] = t["ntc"] / t["demand"] if t["demand"] > 0 else float("nan")
    t["recommended_order"] = float(r.orders[0, DECISION_DAY - w0]) if override is None and window == "external" else None
    days = wi.day.to_numpy()
    traj = pd.DataFrame({
        "day": days, "demand": r.demand[0], "received": r.received[0], "sales": r.sales[0], "lost": r.lost[0],
        "spoilage": r.spoilage[0], "end_on_hand": r.end_on_hand[0], "order_placed": r.orders[0], "scored": days >= w0 + BURN_IN,
        "order_up_to": r.order_up_to[0], "inventory_position": r.inventory_position[0],
    })
    on_hand = float(r.end_on_hand[0, DECISION_DAY - w0]) if window == "external" else float("nan")
    return {"totals": t, "trajectory": traj, "on_hand_at_decision": on_hand, "raw": r}


def ordering_ledger(wi: pd.DataFrame, pipeline: str, ratio: float, shelf_life: int, window: str = "external") -> pd.DataFrame:
    """One row per daily ordering decision: what was known, what was targeted and what was ordered.

    The decision at the end of ``decision_day`` uses the T+1 forecast made that day (horizon 1) at
    the quantile equal to the critical ratio, and the order arrives on ``delivery_day``.
    """
    tr = run(wi, pipeline, ratio, shelf_life, window=window)["trajectory"]
    led = tr.iloc[:-1]  # no order is placed after the last simulated day
    nxt = tr.iloc[1:]
    return pd.DataFrame({
        "decision_day": led.day.to_numpy(), "delivery_day": led.day.to_numpy() + 1, "pipeline": pipeline, "horizon": 1,
        "cost_ratio": ratio, "critical_ratio": critical_ratio(ratio), "selected_quantile": quantile_name(ratio),
        "forecast_value": led.order_up_to.to_numpy(), "inventory_position": led.inventory_position.to_numpy(),
        "recommended_order": led.order_placed.to_numpy(), "demand_next_day": nxt.demand.to_numpy(), "sales_next_day": nxt.sales.to_numpy(),
        "lost_next_day": nxt.lost.to_numpy(), "spoilage_next_day": nxt.spoilage.to_numpy(), "scored_next_day": nxt.scored.to_numpy(),
    })


def compare(wi: pd.DataFrame, pipeline: str, ratio: float, shelf_life: int, override: float) -> dict:
    base = run(wi, pipeline, ratio, shelf_life)
    alt = run(wi, pipeline, ratio, shelf_life, override)
    delta = {k: alt["totals"][k] - base["totals"][k] for k in ("lost", "spoilage", "fill_rate", "ntc", "sales")}
    return {"recommended": base, "override": alt, "delta": delta, "recommended_order": base["totals"]["recommended_order"]}
