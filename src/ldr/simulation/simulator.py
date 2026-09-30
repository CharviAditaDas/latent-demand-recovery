"""Daily perishable inventory simulator with FEFO batches (methodology v2 §13). Vectorized over series.

Event order each day t (owner-specified):
1. receive today's arrivals; 2. add the new batch; 3. apply FEFO; 4. evaluate demand;
5. sell min(demand, available); 6. lost sales = demand − sales; 7. age inventory;
8. expire inventory; 9. record spoilage; 10. record end-of-day inventory; 11. place the next order.

Shelf life S: a batch received on day t can be sold on days t … t+S−1 and expires at the end of
day t+S−1. The inventory is held as ``inv[:, j]`` = units that expire at the end of day t + j
(j = 0 … S−1). FEFO sells from j = 0 upward.

Lead time L: an order placed at the end of day t arrives at the start of day t + L (L ≥ 1).
The simulator censors its own observations: sales never exceed available inventory.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

VERSION = "sim-1.0"
BURN_IN = 7


@dataclass
class SimResult:
    demand: np.ndarray  # (N, T)
    sales: np.ndarray
    lost: np.ndarray
    spoilage: np.ndarray
    received: np.ndarray
    orders: np.ndarray  # order placed at end of day t
    end_on_hand: np.ndarray
    burn_in: int

    def scored(self, a: np.ndarray) -> np.ndarray:
        return a[:, self.burn_in:]

    def totals(self) -> dict:
        s = self.scored
        return {
            "demand": s(self.demand).sum(1), "sales": s(self.sales).sum(1), "lost": s(self.lost).sum(1),
            "spoilage": s(self.spoilage).sum(1), "received": s(self.received).sum(1),
            "exposure_mean_on_hand": s(self.end_on_hand).mean(1), "orders": s(self.orders).sum(1),
        }


def _fefo_consume(inv: np.ndarray, qty: np.ndarray) -> np.ndarray:
    """Remove ``qty`` from inv columns in FEFO order (in place). Returns units taken."""
    remaining = qty.copy()
    taken = np.zeros_like(qty)
    for j in range(inv.shape[1]):
        t = np.minimum(inv[:, j], remaining)
        inv[:, j] -= t
        remaining -= t
        taken += t
    return taken


def simulate(demand: np.ndarray, up_to_next: np.ndarray, shelf_life: int, lead_time: int = 1,
             median_next: np.ndarray | None = None, up_to_next2: np.ndarray | None = None,
             order_override: np.ndarray | None = None, burn_in: int = BURN_IN) -> SimResult:
    """Run the policy over a window of T days.

    ``up_to_next[:, t]`` is the order-up-to level for day t+1, decided at the end of day t
    (the h = 1 forecast from origin t). For L = 2, ``up_to_next2[:, t]`` is the level for day t+2
    and ``median_next[:, t]`` is the median demand forecast for day t+1, used for projection.
    ``order_override[:, t]`` (NaN = use the policy) replaces the order placed at the end of day t.
    The initial state is zero on-hand and zero outstanding.
    """
    demand = np.asarray(demand, np.float64)
    N, T = demand.shape
    S, L = int(shelf_life), int(lead_time)
    if S < 1 or L < 1:
        raise ValueError("shelf life and lead time must be >= 1 day (L = 0 is equivalent to L = 1; D-022)")
    if L == 2 and (median_next is None or up_to_next2 is None):
        raise ValueError("L = 2 needs median_next and up_to_next2")
    if L > 2:
        raise ValueError("only L in {1, 2} is implemented")
    inv = np.zeros((N, S))
    pipe = np.zeros((N, L))  # pipe[:, k] arrives k+1 mornings from now
    out = {k: np.zeros((N, T)) for k in ("sales", "lost", "spoilage", "received", "orders", "end_on_hand")}
    for t in range(T):
        # 1-2. receive today's arrivals as a new batch with the longest remaining life
        arr = pipe[:, 0].copy()
        pipe = np.concatenate([pipe[:, 1:], np.zeros((N, 1))], 1)
        inv[:, S - 1] += arr
        out["received"][:, t] = arr
        # 3-6. FEFO sales against demand, never above available inventory
        available = inv.sum(1)
        sales = _fefo_consume(inv, np.minimum(demand[:, t], available))
        out["sales"][:, t] = sales
        out["lost"][:, t] = demand[:, t] - sales
        # 7-9. age: units in column 0 reach the end of their final usable day and expire
        out["spoilage"][:, t] = inv[:, 0]
        inv = np.concatenate([inv[:, 1:], np.zeros((N, 1))], 1)
        # 10. end-of-day on-hand (all of it is usable tomorrow)
        on_hand = inv.sum(1)
        out["end_on_hand"][:, t] = on_hand
        # 11. place the next order
        if t < T - 1:
            if L == 1:
                q = np.maximum(0.0, up_to_next[:, t] - on_hand - pipe.sum(1))  # IP = on-hand + outstanding
            else:
                proj = inv.copy()
                proj[:, S - 1] += pipe[:, 0]  # tomorrow's arrival (placed yesterday)
                _fefo_consume(proj, np.minimum(np.nan_to_num(median_next[:, t]), proj.sum(1)))
                proj_left = proj[:, 1:].sum(1)  # column 0 would expire tomorrow night
                q = np.maximum(0.0, up_to_next2[:, t] - proj_left)
            q = np.nan_to_num(q, nan=0.0)
            if order_override is not None:
                ov = order_override[:, t]
                q = np.where(np.isnan(ov), q, np.maximum(ov, 0.0))
            pipe[:, L - 1] += q
            out["orders"][:, t] = q
    res = SimResult(demand=demand, burn_in=burn_in, **out)
    check_invariants(res)
    return res


def check_invariants(r: SimResult, tol: float = 1e-9) -> None:
    assert (r.sales <= r.demand + tol).all(), "sales exceed demand"
    assert (r.lost >= -tol).all() and np.allclose(r.lost, r.demand - r.sales), "lost sales equation violated"
    assert (r.end_on_hand >= -tol).all() and (r.spoilage >= -tol).all(), "negative inventory"
    # flow balance: received = sales + spoilage + change in on-hand (initial on-hand is 0)
    assert np.allclose(r.received.sum(1), r.sales.sum(1) + r.spoilage.sum(1) + r.end_on_hand[:, -1]), "flow balance violated"
