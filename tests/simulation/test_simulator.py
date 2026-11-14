"""Simulator, Newsvendor and economics invariants (owner-required tests)."""

import numpy as np
import pytest

from ldr.economics.value import bootstrap_rev, ntc, operational, pooled, rev
from ldr.inventory.policy import COST_RATIOS, critical_ratio, order_quantity, quantile_for_ratio
from ldr.simulation.simulator import check_invariants, simulate


def const(n, t, v):
    return np.full((n, t), float(v))


def test_critical_ratio_mapping():
    assert [round(critical_ratio(r), 4) for r in COST_RATIOS] == [0.2, 0.3333, 0.5, 0.6667, 0.8]
    # final phase (D-032): the forecast quantile is the exact critical ratio (1/3, 2/3), no longer the rounded 0.3333 / 0.6667
    assert [quantile_for_ratio(r) for r in COST_RATIOS] == pytest.approx([0.20, 1 / 3, 0.50, 2 / 3, 0.80], abs=1e-15)
    assert order_quantity([5, 2], [3, 4]).tolist() == [2, 0]


def test_censoring_rule_120_vs_80():
    # day 0: no inventory; order-up-to 80 arrives day 1; demand 120 on day 1
    d = np.array([[0.0, 120.0, 0.0]])
    r = simulate(d, up_to_next=const(1, 3, 80), shelf_life=3, burn_in=0)
    assert r.sales[0, 1] == 80 and r.lost[0, 1] == 40
    assert (r.sales <= r.demand).all()


def test_zero_initial_state_and_lead_time_one():
    d = const(1, 4, 5)
    r = simulate(d, up_to_next=const(1, 4, 5), shelf_life=2, burn_in=0)
    assert r.received[0, 0] == 0 and r.lost[0, 0] == 5  # nothing on hand on day 0
    assert r.orders[0, 0] == 5 and r.received[0, 1] == 5  # order at end of day 0 arrives start of day 1
    assert r.orders[0, -1] == 0  # no order after the last day


def test_lead_time_two_arrival_timing():
    d = const(1, 5, 1)
    r = simulate(d, up_to_next=const(1, 5, 1), up_to_next2=const(1, 5, 1), median_next=const(1, 5, 1), shelf_life=3, lead_time=2, burn_in=0)
    assert r.received[0, 1] == 0 and r.received[0, 2] == pytest.approx(r.orders[0, 0])


def test_fefo_and_expiry():
    # shelf life 2: batch received day 1 sellable days 1-2, expires end of day 2
    d = np.array([[0.0, 0.0, 0.0, 3.0]])
    ov = np.array([[10.0, np.nan, np.nan, np.nan]])  # order 10 at end of day 0, nothing else
    r = simulate(d, up_to_next=const(1, 4, 0), shelf_life=2, order_override=ov, burn_in=0)
    assert r.received[0, 1] == 10
    assert r.spoilage[0, 2] == 10  # unsold units expire after their last usable day
    assert r.sales[0, 3] == 0 and r.lost[0, 3] == 3  # expired inventory cannot be sold


def test_fefo_sells_oldest_first():
    d = np.array([[0.0, 0.0, 4.0, 0.0, 0.0]])
    ov = np.array([[5.0, 5.0, np.nan, np.nan, np.nan]])  # batches received day 1 and day 2
    r = simulate(d, up_to_next=const(1, 5, 0), shelf_life=3, order_override=ov, burn_in=0)
    # oldest batch (day-1 arrival, expires end of day 3) sold first: 4 sold from it, 1 left expires end of day 3
    assert r.spoilage[0, 3] == pytest.approx(1.0)
    assert r.spoilage[0, 4] == pytest.approx(5.0)


def test_shelf_life_one_never_carries_inventory():
    rng = np.random.default_rng(0)
    d = rng.gamma(2, 1, (50, 20))
    r = simulate(d, up_to_next=rng.gamma(2, 1, (50, 20)), shelf_life=1, burn_in=0)
    assert np.allclose(r.end_on_hand, 0)


@pytest.mark.parametrize("S,L", [(1, 1), (3, 1), (5, 2), (7, 2)])
def test_invariants_random(S, L):
    rng = np.random.default_rng(S * 10 + L)
    d = rng.gamma(1.5, 2, (200, 20))
    up = rng.gamma(2, 2, (200, 20))
    r = simulate(d, up_to_next=up, up_to_next2=up * 1.1, median_next=up * 0.8, shelf_life=S, lead_time=L)
    check_invariants(r)
    assert (r.sales <= r.demand + 1e-12).all() and np.allclose(r.lost, r.demand - r.sales) and (r.end_on_hand >= 0).all()
    avail = np.zeros_like(d)
    avail[:, 0] = r.received[:, 0]
    avail[:, 1:] = r.end_on_hand[:, :-1] + r.received[:, 1:]
    assert (r.sales <= avail + 1e-9).all()


def test_identical_inputs_give_identical_outcomes():
    rng = np.random.default_rng(1)
    d = rng.gamma(2, 1, (30, 15))
    up = rng.gamma(2, 1, (30, 15))
    a = simulate(d, up_to_next=up, shelf_life=3)
    b = simulate(d, up_to_next=up.copy(), shelf_life=3)
    for k in ("sales", "lost", "spoilage", "orders"):
        np.testing.assert_array_equal(getattr(a, k), getattr(b, k))


def test_burn_in_excluded_from_totals():
    d = np.concatenate([const(1, 7, 100), const(1, 3, 1)], 1)
    r = simulate(d, up_to_next=const(1, 10, 1), shelf_life=1)
    assert r.totals()["demand"][0] == 3


def test_ntc_rev_and_na_denominators():
    assert ntc(10, 4, cu=2.0) == pytest.approx(24.0)
    assert rev(10.0, 8.0) == pytest.approx(0.2)
    assert rev(0.0, 1.0) == pytest.approx(-1e6)
    op = operational({"lost": np.array([0.0]), "sales": np.array([0.0]), "demand": np.array([0.0]),
                      "spoilage": np.array([0.0]), "received": np.array([0.0]), "exposure_mean_on_hand": np.array([0.0])})
    assert np.isnan(op["fill_rate"][0]) and np.isnan(op["spoilage_rate"][0]) and np.isnan(op["lost_sales_rate"][0])
    p = pooled({"lost": np.array([1.0, 1.0]), "sales": np.array([3.0, 1.0]), "demand": np.array([4.0, 2.0]),
                "spoilage": np.array([1.0, 0.0]), "received": np.array([4.0, 1.0]), "exposure_mean_on_hand": np.array([1.0, 3.0]), "orders": np.array([1.0, 1.0])})
    assert p["fill_rate"] == pytest.approx(4 / 6) and p["spoilage_rate"] == pytest.approx(1 / 5)


def test_bootstrap_rev_contains_point():
    rng = np.random.default_rng(2)
    lr, sr = rng.gamma(2, 1, 300), rng.gamma(2, 1, 300)
    b = bootstrap_rev(lr, sr, lr * 0.9, sr * 1.02, cu=1.0, n_boot=300)
    assert b["ci95"][0] <= b["rev"] <= b["ci95"][1]
