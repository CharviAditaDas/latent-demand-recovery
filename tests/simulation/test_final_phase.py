"""Final-phase tests: exact Newsvendor quantile mapping, rolling daily ordering, FEFO/expiry,
pairing, normalized NTC, ΔNTC% and the paired series bootstrap (frozen specification §36)."""

import importlib.util
import itertools

import numpy as np
import pytest

from ldr.economics import value as V
from ldr.forecasting.models import (
    CR_QUANTILES,
    DISPLAY_QUANTILES,
    HORIZONS,
    NV_LABEL,
    NV_LEVELS,
    NV_QUANTILES,
    coverage,
    decision_set,
    nv_grid,
    nv_seed,
    pinball,
    seed_for,
)
from ldr.inventory.policy import (
    COST_RATIOS,
    critical_ratio,
    order_quantity,
    quantile_for_ratio,
    quantile_key,
    quantile_name,
)
from ldr.simulation.outputs import daily_portfolio, daily_trajectories
from ldr.simulation.simulator import BURN_IN, simulate
from ldr.utils.paths import REPO_ROOT


def const(n, t, v):
    return np.full((n, t), float(v))


def _script(name):
    spec = importlib.util.spec_from_file_location(f"ldr_script_{name}", REPO_ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ quantile mapping
@pytest.mark.parametrize("ratio,cr,name,key", [
    (0.25, 0.20, "Q20", "q20"), (0.50, 1 / 3, "Q33.3", "q33"), (1.00, 0.50, "Q50", "q50"),
    (2.00, 2 / 3, "Q66.7", "q67"), (4.00, 0.80, "Q80", "q80")])
def test_cost_ratio_maps_to_exact_critical_ratio_and_quantile(ratio, cr, name, key):
    assert critical_ratio(ratio) == pytest.approx(cr, abs=1e-15)
    assert quantile_for_ratio(ratio) == pytest.approx(cr, abs=1e-15)  # exact, not the rounded 0.3333 / 0.6667
    assert quantile_name(ratio) == name and quantile_key(ratio) == key
    assert NV_LABEL[quantile_for_ratio(ratio)] == key  # the policy level is one of the trained decision levels


def test_only_the_five_frozen_cost_scenarios_exist():
    assert COST_RATIOS == (0.25, 0.5, 1.0, 2.0, 4.0)
    assert tuple(quantile_for_ratio(r) for r in COST_RATIOS) == NV_LEVELS
    for bad in (0.1, 3.0, 8.0):
        with pytest.raises(ValueError):
            quantile_for_ratio(bad)


def test_extension_grid_covers_new_quantiles_and_all_horizons():
    grid = nv_grid()
    assert NV_QUANTILES == (0.20, 1 / 3, 2 / 3, 0.80) and 0.50 not in NV_QUANTILES  # the median is reused, not refitted
    assert len(grid) == 4 * 7 and {h for _, h in grid} == set(HORIZONS) == set(range(1, 8))
    assert len({nv_seed(q, h) for q, h in grid}) == len(grid)
    for h in (1, 2):  # same seeds as the frozen forecast-1.0 models at the unrounded levels
        assert nv_seed(0.20, h) == seed_for(0.20, h) and nv_seed(0.80, h) == seed_for(0.80, h)
        assert nv_seed(1 / 3, h) == seed_for(0.3333, h) and nv_seed(2 / 3, h) == seed_for(0.6667, h)
    frozen_seeds = {seed_for(q, h) for q in DISPLAY_QUANTILES for h in HORIZONS}
    assert not frozen_seeds & {nv_seed(q, h) for q, h in grid}  # never collides with a frozen display model
    assert CR_QUANTILES == (0.20, 0.3333, 0.6667, 0.80)  # the frozen forecast-1.0 grid is left as it was


# ------------------------------------------------------------------ non-crossing decision set
def test_decision_set_keeps_the_frozen_median_and_never_crosses():
    rng = np.random.default_rng(0)
    q = rng.gamma(2, 1, (5, 4000)) - 0.3  # deliberately unordered, some negative
    q50 = rng.gamma(2, 1, 4000)
    out = decision_set(q[0], q[1], q50, q[2], q[3])
    np.testing.assert_array_equal(out[2], q50)
    st = np.stack(out, 1)
    assert (np.diff(st, axis=1) >= -1e-12).all() and (st >= 0).all()
    ordered = decision_set([0.5], [1.0], [2.0], [3.0], [4.0])
    assert [float(a[0]) for a in ordered] == [0.5, 1.0, 2.0, 3.0, 4.0]  # already ordered: nothing moves


def test_decision_set_is_the_minimum_change_projection():
    grid = np.linspace(0, 4, 81)
    for a, b, c in [(3.0, 1.0, 2.5), (1.0, 3.0, 2.0), (3.5, 3.0, 2.0), (0.5, 0.2, 2.0)]:
        lo1, lo2, _, _, _ = decision_set([a], [b], [c], [c], [c])
        feas = [(x, y) for x, y in itertools.product(grid, grid) if x <= y <= c]
        best = min(feas, key=lambda xy: (xy[0] - a) ** 2 + (xy[1] - b) ** 2)
        assert (float(lo1[0]), float(lo2[0])) == pytest.approx(best, abs=1e-9)
        _, _, _, hi1, hi2 = decision_set([c], [c], [c], [a], [b])
        feas = [(x, y) for x, y in itertools.product(grid, grid) if c <= x <= y]
        best = min(feas, key=lambda xy: (xy[0] - a) ** 2 + (xy[1] - b) ** 2)
        assert (float(hi1[0]), float(hi2[0])) == pytest.approx(best, abs=1e-9)


def test_pinball_and_coverage_hand_cases():
    y, f = np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 2.0, 2.0, 2.0])
    # under-forecast errors (2 and 1 units) weigh q, the over-forecast error (1 unit) weighs 1 − q
    assert pinball(y, f, 0.8) == pytest.approx((0.2 * 1 + 0 + 0.8 * 1 + 0.8 * 2) / 4)
    assert coverage(y, f) == pytest.approx(0.5)  # y ≤ forecast for 1.0 and 2.0
    assert coverage(np.arange(1, 11), np.full(10, 2)) == pytest.approx(0.2)


# ------------------------------------------------------------------ order-up-to rule
def test_order_quantity_formula_never_negative():
    np.testing.assert_allclose(order_quantity([5, 2, 3, 0], [3, 4, 3, 0]), [2, 0, 0, 0])
    rng = np.random.default_rng(1)
    s, ip = rng.gamma(2, 2, 1000), rng.gamma(2, 2, 1000)
    q = order_quantity(s, ip)
    assert (q >= 0).all() and np.allclose(q, np.maximum(0, s - ip))


@pytest.mark.parametrize("S", [1, 3, 5, 7])
def test_every_simulated_order_equals_target_minus_inventory_position(S):
    rng = np.random.default_rng(S)
    d, up = rng.gamma(1.5, 2, (60, 20)), rng.gamma(2, 2, (60, 20))
    r = simulate(d, up_to_next=up, shelf_life=S)
    np.testing.assert_allclose(r.order_up_to[:, :-1], up[:, :-1])  # the target is that day's forecast quantile
    np.testing.assert_allclose(r.inventory_position[:, :-1], r.end_on_hand[:, :-1])  # L = 1: nothing outstanding at decision time
    np.testing.assert_allclose(r.orders[:, :-1], np.maximum(0, r.order_up_to[:, :-1] - r.inventory_position[:, :-1]))
    assert (r.orders >= 0).all()


def test_no_order_when_inventory_position_covers_the_target():
    d = np.array([[0.0, 0.0, 0.0, 0.0]])
    up = np.array([[10.0, 4.0, 12.0, 0.0]])  # day 1 target (4) is below the 10 units on hand
    r = simulate(d, up_to_next=up, shelf_life=5, burn_in=0)
    assert r.orders[0].tolist() == [10.0, 0.0, 2.0, 0.0]
    assert r.inventory_position[0, :3].tolist() == [0.0, 10.0, 10.0]


# ------------------------------------------------------------------ lead time, FEFO, expiry
def test_order_placed_on_day_t_arrives_on_day_t_plus_one():
    rng = np.random.default_rng(3)
    d, up = rng.gamma(2, 1, (40, 15)), rng.gamma(2, 2, (40, 15))
    r = simulate(d, up_to_next=up, shelf_life=3, burn_in=0)
    np.testing.assert_allclose(r.received[:, 1:], r.orders[:, :-1])
    assert (r.received[:, 0] == 0).all()  # zero initial state: nothing arrives on the first day


@pytest.mark.parametrize("S", [1, 3, 5, 7])
def test_units_expire_exactly_at_the_end_of_their_shelf_life(S):
    T = S + 4
    d = np.zeros((1, T))
    ov = np.full((1, T), np.nan)
    ov[0, 0] = 6.0  # one batch, received on day 1
    r = simulate(d, up_to_next=const(1, T, 0), shelf_life=S, order_override=ov, burn_in=0)
    last_usable = 1 + S - 1
    assert r.spoilage[0, last_usable] == 6.0 and r.spoilage[0].sum() == 6.0
    assert (r.end_on_hand[0, 1:last_usable] == 6.0).all() and r.end_on_hand[0, last_usable] == 0.0
    # sellable on its last usable day, not one day later
    for day, sold in ((last_usable, 6.0), (last_usable + 1, 0.0)):
        d2 = np.zeros((1, T))
        d2[0, day] = 6.0
        r2 = simulate(d2, up_to_next=const(1, T, 0), shelf_life=S, order_override=ov, burn_in=0)
        assert r2.sales[0, day] == sold and r2.lost[0, day] == 6.0 - sold


def test_fefo_issues_the_earliest_expiring_batch_first():
    # batches of 5 arrive on day 1 (expires end of day 3) and day 2 (expires end of day 4); 6 units sold on day 2
    d = np.array([[0.0, 0.0, 6.0, 0.0, 0.0, 0.0]])
    ov = np.array([[5.0, 5.0, np.nan, np.nan, np.nan, np.nan]])
    r = simulate(d, up_to_next=const(1, 6, 0), shelf_life=3, order_override=ov, burn_in=0)
    assert r.sales[0, 2] == 6.0
    assert r.spoilage[0, 3] == 0.0  # the older batch was fully issued first, so nothing of it expires
    assert r.spoilage[0, 4] == pytest.approx(4.0)  # only the newer batch has units left
    # FIFO-by-arrival and FEFO coincide here; LIFO would have spoiled 4 units of the older batch on day 3
    assert r.spoilage[0].sum() == pytest.approx(4.0)


def test_lost_sales_and_spoilage_are_recorded_exactly():
    d = np.array([[0.0, 7.0, 1.0, 0.0]])
    ov = np.array([[5.0, 4.0, np.nan, np.nan]])
    r = simulate(d, up_to_next=const(1, 4, 0), shelf_life=1, order_override=ov, burn_in=0)
    assert r.sales[0].tolist() == [0.0, 5.0, 1.0, 0.0]
    assert r.lost[0].tolist() == [0.0, 2.0, 0.0, 0.0]  # unmet demand = demand − sales
    assert r.spoilage[0].tolist() == [0.0, 0.0, 3.0, 0.0]  # 4 received, 1 sold, 3 expire unsold
    assert (r.lost >= 0).all() and (r.spoilage >= 0).all()


# ------------------------------------------------------------------ rolling daily decisions, no look-ahead
def test_a_new_decision_is_made_every_day():
    d = const(1, 8, 3)
    up = np.array([[3.0, 6.0, 2.0, 9.0, 4.0, 4.0, 7.0, 0.0]])
    r = simulate(d, up_to_next=up, shelf_life=1, burn_in=0)
    assert r.orders[0, :-1].tolist() == up[0, :-1].tolist()  # S = 1: nothing carries over, so each day's order is that day's target
    assert len(set(r.orders[0, :-1])) > 1  # not one static order applied to the whole period
    static = simulate(d, up_to_next=const(1, 8, up[0, 0]), shelf_life=1, burn_in=0)
    assert not np.array_equal(static.orders, r.orders)


@pytest.mark.parametrize("S", [1, 3, 7])
def test_decisions_use_only_information_available_at_decision_time(S):
    rng = np.random.default_rng(10 + S)
    d, up = rng.gamma(1.5, 2, (50, 20)), rng.gamma(2, 2, (50, 20))
    base = simulate(d, up_to_next=up, shelf_life=S)
    for t in (3, 9, 15):
        d2, up2 = d.copy(), up.copy()
        d2[:, t + 1 :] *= 7.0  # the future changes completely...
        up2[:, t + 1 :] = 0.0
        alt = simulate(d2, up_to_next=up2, shelf_life=S)
        for k in ("orders", "inventory_position", "order_up_to", "sales", "lost", "spoilage", "end_on_hand"):
            np.testing.assert_array_equal(getattr(alt, k)[:, : t + 1], getattr(base, k)[:, : t + 1])  # ...and nothing up to day t moves


def test_policy_inputs_align_each_decision_day_with_its_own_forecast_origin():
    sim = _script("run_simulation")
    n = 3
    nv = {f"{k}_h{h}": np.arange(97, dtype=float)[None, :] * np.ones((n, 1)) + off + h * 1000
          for off, k in enumerate(("q20", "q33", "q50", "q67", "q80")) for h in (1, 2)}
    for ratio, off in zip(COST_RATIOS, range(5)):
        pi = sim.policy_inputs(nv, 83, 96, ratio, 1)
        assert set(pi) == {"up_to_next"} and pi["up_to_next"].shape == (n, 14)
        # column t is the h = 1 forecast made at origin day 83 + t at this ratio's own quantile
        np.testing.assert_array_equal(pi["up_to_next"][0], np.arange(83, 97) + off + 1000)


# ------------------------------------------------------------------ pairing and isolation
def test_raw_and_recovered_policies_face_identical_demand():
    sim = _script("run_simulation")
    rng = np.random.default_rng(5)
    demand = rng.gamma(2, 1, (30, 14))
    fcs = {p: {f"{k}_h{h}": rng.gamma(2, m, (30, 97)) for k in ("q20", "q33", "q50", "q67", "q80") for h in (1, 2)}
           for p, m in (("raw", 1.0), ("recovered", 1.3))}
    for L in (1, 2):
        res = sim.run_pair(demand, fcs, 83, 96, 2.0, 3, L)
        np.testing.assert_array_equal(res["raw"].demand, res["recovered"].demand)
        np.testing.assert_array_equal(res["raw"].demand, demand)
        assert res["raw"].burn_in == res["recovered"].burn_in == BURN_IN == 7
        assert not np.array_equal(res["raw"].orders, res["recovered"].orders)  # only the policy input differs
    bad = {"raw": simulate(demand, up_to_next=fcs["raw"]["q50_h1"][:, 83:97], shelf_life=3),
           "recovered": simulate(demand * 1.01, up_to_next=fcs["recovered"]["q50_h1"][:, 83:97], shelf_life=3)}
    with pytest.raises(AssertionError):
        sim.check_pair(bad, 1)


def test_no_cross_series_and_no_cross_scenario_contamination():
    rng = np.random.default_rng(6)
    d, up = rng.gamma(2, 1, (40, 16)), rng.gamma(2, 1.2, (40, 16))
    d0, up0 = d.copy(), up.copy()
    full = simulate(d, up_to_next=up, shelf_life=5)
    idx = np.array([3, 17, 29])
    part = simulate(d[idx], up_to_next=up[idx], shelf_life=5)
    for k in ("orders", "sales", "lost", "spoilage", "end_on_hand"):
        np.testing.assert_array_equal(getattr(full, k)[idx], getattr(part, k))  # a series depends on no other series
    other = simulate(d, up_to_next=up * 3, shelf_life=1)  # a different scenario in between
    again = simulate(d, up_to_next=up, shelf_life=5)
    assert not np.array_equal(other.orders, full.orders)
    np.testing.assert_array_equal(again.orders, full.orders)
    np.testing.assert_array_equal(d, d0)  # inputs are never modified in place
    np.testing.assert_array_equal(up, up0)


def test_burn_in_days_are_simulated_but_not_scored():
    d = np.concatenate([const(2, 7, 50), const(2, 4, 2)], 1)
    r = simulate(d, up_to_next=const(2, 11, 2), shelf_life=1)
    t = r.totals()
    assert t["demand"].tolist() == [8.0, 8.0] and r.scored(r.demand).shape == (2, 4)
    assert r.lost[:, :7].sum() > 0  # the burn-in really happened; it is only excluded from the metrics


# ------------------------------------------------------------------ NTC, ΔNTC%, secondary metrics
def test_ntc_hand_computed():
    # Cu = 2, Co = 1: (2·10 + 1·4) / 100 = 0.24
    assert V.ntc_normalized([6, 4], [1, 3], [70, 30], cu=2.0) == pytest.approx(0.24)
    assert V.ntc_normalized([10], [4], [100], cu=0.25) == pytest.approx((2.5 + 4) / 100)
    assert V.ntc(10, 4, cu=2.0) / 100 == pytest.approx(V.ntc_normalized([10], [4], [100], cu=2.0))  # numerator / ΣDemand
    assert np.isnan(V.ntc_normalized([0], [0], [0], cu=1.0))  # zero demand: NA, never 0


def test_delta_ntc_pct_sign_and_magnitude():
    assert V.delta_ntc_pct(0.24, 0.18) == pytest.approx(25.0)  # recovered is cheaper: positive
    assert V.delta_ntc_pct(0.20, 0.25) == pytest.approx(-25.0)  # recovered is dearer: negative
    assert V.delta_ntc_pct(0.20, 0.20) == pytest.approx(0.0)
    assert np.isnan(V.delta_ntc_pct(0.0, 0.1))
    np.testing.assert_allclose(V.delta_ntc_pct([0.4, 0.5], [0.3, 0.6]), [25.0, -20.0])
    assert V.delta_ntc_pct(0.24, 0.18) == pytest.approx(100 * V.rev(24.0, 18.0))  # same quantity as REV × 100


def test_ci_interpretation_rule():
    assert V.ci_verdict(1.0, 5.0) == "recovered lower cost"
    assert V.ci_verdict(-5.0, -1.0) == "recovered higher cost"
    assert V.ci_verdict(-1.0, 2.0) == "no clear difference"
    assert V.ci_verdict(0.0, 2.0) == "no clear difference"  # the interval must lie entirely above 0
    assert V.ci_verdict(float("nan"), 1.0) == "unavailable"


def test_secondary_metrics_and_bounds():
    rng = np.random.default_rng(8)
    r = simulate(rng.gamma(2, 1, (100, 20)), up_to_next=rng.gamma(2, 1.5, (100, 20)), shelf_life=3)
    p = V.pooled(r.totals())
    assert 0 <= p["fill_rate"] <= 1 and p["fill_rate"] + p["lost_sales_rate"] == pytest.approx(1.0)
    assert p["spoilage_per_demand"] == pytest.approx(p["spoilage"] / p["demand"])
    assert p["spoilage_rate"] == pytest.approx(p["spoilage"] / p["received"])
    assert p["lost"] >= 0 and p["spoilage"] >= 0 and p["exposure_mean_on_hand"] >= 0


def test_order_divergence_hand_case():
    od = V.order_divergence([[10.0, 0.0], [4.0, 2.0]], [[10.5, 0.0], [6.0, 1.0]])
    assert od["mean_abs_order_diff"] == pytest.approx((0.5 + 0 + 2 + 1) / 4)
    assert od["rel_total_order_diff"] == pytest.approx((17.5 - 16) / 16)
    assert od["share_material_order_change"] == pytest.approx(0.5)  # 5% no; identical no; +2 yes; −1 yes
    assert od["share_orders_higher_recovered"] == pytest.approx(0.5) and od["share_orders_lower_recovered"] == pytest.approx(0.25)
    with pytest.raises(ValueError):
        V.order_divergence([[1.0, 2.0]], [[1.0]])


# ------------------------------------------------------------------ paired series bootstrap
def test_bootstrap_point_estimate_matches_the_pooled_formula():
    lr, sr, lc, sc, dm = [4.0, 6.0], [1.0, 1.0], [2.0, 4.0], [2.0, 2.0], [50.0, 50.0]
    b = V.bootstrap_delta_ntc(lr, sr, lc, sc, dm, cu=2.0, n_boot=50)
    assert b["ntc_raw"] == pytest.approx(0.22) and b["ntc_recovered"] == pytest.approx(0.16)
    assert b["delta_ntc_pct"] == pytest.approx(100 * (0.22 - 0.16) / 0.22)
    assert b["n_series"] == 2 and b["n_boot"] == 50


def test_bootstrap_is_degenerate_when_every_series_is_identical():
    n = 40
    b = V.bootstrap_delta_ntc(np.full(n, 3.0), np.full(n, 1.0), np.full(n, 2.0), np.full(n, 1.0), np.full(n, 10.0), cu=1.0, n_boot=200)
    assert b["delta_ntc_pct"] == pytest.approx(25.0)
    assert b["ci95"] == pytest.approx([25.0, 25.0]) and b["verdict"] == "recovered lower cost"


def test_bootstrap_preserves_the_raw_recovered_pairing():
    # recovered cost is exactly half the raw cost in every series, while series differ wildly in size.
    # With intact pairing every replicate gives exactly 50%; resampling the two arms independently would not.
    rng = np.random.default_rng(9)
    lost_raw, spoil_raw, dm = rng.gamma(1, 20, 300), rng.gamma(1, 5, 300), rng.gamma(1, 100, 300) + 1
    b = V.bootstrap_delta_ntc(lost_raw, spoil_raw, lost_raw / 2, spoil_raw / 2, dm, cu=2.0, n_boot=500)
    assert b["ci95"] == pytest.approx([50.0, 50.0], abs=1e-9)
    w = np.random.default_rng(1).multinomial(300, np.full(300, 1 / 300), size=200)
    w2 = np.random.default_rng(2).multinomial(300, np.full(300, 1 / 300), size=200)
    cost = V.ntc(lost_raw, spoil_raw, 2.0)
    broken = 100 * (1 - (w2 @ (cost / 2) / (w2 @ dm)) / (w @ cost / (w @ dm)))
    assert np.ptp(broken) > 1.0  # the unpaired version is visibly noisy, so the test above is discriminating
    with pytest.raises(ValueError):
        V.bootstrap_delta_ntc(lost_raw, spoil_raw, lost_raw[:-1], spoil_raw[:-1], dm, cu=1.0)


def test_bootstrap_resamples_series_and_is_reproducible():
    rng = np.random.default_rng(11)
    n = 200
    lr, sr, dm = rng.gamma(2, 3, n), rng.gamma(2, 1, n), rng.gamma(2, 20, n) + 1
    lc, sc = lr * rng.uniform(0.6, 1.1, n), sr * rng.uniform(0.9, 1.4, n)
    a = V.bootstrap_delta_ntc(lr, sr, lc, sc, dm, cu=1.0, n_boot=400, seed=7000)
    b = V.bootstrap_delta_ntc(lr, sr, lc, sc, dm, cu=1.0, n_boot=400, seed=7000)
    assert a == b and a["ci95"][0] <= a["delta_ntc_pct"] <= a["ci95"][1]
    # manual replicate loop: draw n series with replacement, keep each series' raw/recovered/demand together
    g = np.random.default_rng(7000)
    counts = g.multinomial(n, np.full(n, 1 / n), size=400)
    vals = []
    for c in counts:
        i = np.repeat(np.arange(n), c)
        raw = V.ntc_normalized(lr[i], sr[i], dm[i], 1.0)
        rec = V.ntc_normalized(lc[i], sc[i], dm[i], 1.0)
        vals.append(100 * (raw - rec) / raw)
    assert a["ci95"] == pytest.approx(list(np.quantile(vals, [0.025, 0.975])), rel=1e-9)
    # ΣDemand cancels inside each replicate, so the CI equals the sim-1.0 REV interval × 100
    old = V.bootstrap_rev(lr, sr, lc, sc, cu=1.0, n_boot=400, seed=7000)
    assert a["ci95"] == pytest.approx([100 * x for x in old["ci95"]], rel=1e-9)


def test_daily_tables_are_consistent_with_the_pooled_totals():
    sim = _script("run_simulation")
    rng = np.random.default_rng(12)
    demand = rng.gamma(2, 1, (25, 14))
    fcs = {p: {f"{k}_h{h}": rng.gamma(2, m, (25, 97)) for k in ("q20", "q33", "q50", "q67", "q80") for h in (1, 2)}
           for p, m in (("raw", 1.0), ("recovered", 1.3))}
    res = sim.run_pair(demand, fcs, 83, 96, 1.0, 3, 1)
    keys = {"store_id": np.arange(25), "product_id": np.arange(25) + 100}
    tr = daily_trajectories(res, keys, 83, 1.0, 3, "X")
    assert tr["scenario_id"].unique().to_list() == ["X"]
    assert tr.height == 25 * 14 and tr["day"].min() == 83 and tr["day"].max() == 96
    sc = tr.filter(tr["scored"])
    for p in ("raw", "recovered"):
        tot = res[p].totals()
        assert sc[f"lost_{p}"].sum() == pytest.approx(tot["lost"].sum(), rel=1e-5)
        assert sc[f"spoilage_{p}"].sum() == pytest.approx(tot["spoilage"].sum(), rel=1e-5)
        assert sc[f"order_{p}"].sum() == pytest.approx(tot["orders"].sum(), rel=1e-5)
    dp = daily_portfolio(res, "X", 83)
    assert len(dp) == 2 * 14 and sum(r["scored"] for r in dp) == 2 * 7
    assert sum(r["lost"] for r in dp if r["pipeline"] == "raw" and r["scored"]) == pytest.approx(res["raw"].totals()["lost"].sum())
    rows, per, _, grid = sim.summarize(res, 1.0, {"scenario_id": "X"})
    assert grid["delta_ntc_pct"] == pytest.approx(100 * (grid["ntc_raw"] - grid["ntc_recovered"]) / grid["ntc_raw"])
    assert grid["ntc_raw"] == pytest.approx(per["ntc_raw"].sum() / per["demand_raw"].sum())
    assert grid["verdict"] == V.ci_verdict(grid["ci95_low"], grid["ci95_high"]) and grid["quantile"] == "Q50"
