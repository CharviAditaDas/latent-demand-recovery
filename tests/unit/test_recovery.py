"""Recovery-layer tests on a small synthetic cube (no dataset needed)."""

import numpy as np
import pytest

from ldr.data.cube import Cube
from ldr.evaluation.metrics import mae, wape, wpe
from ldr.recovery import features as F
from ldr.recovery.conformal import Conformal, coverage
from ldr.recovery.engine import masked_evaluation, recover_natural
from ldr.recovery.masking import EpisodeLibrary, apply_mask
from ldr.recovery.methods import SeasonalProfile, TobitRecovery


def synthetic_cube(n=60, d=97, seed=0) -> Cube:
    rng = np.random.default_rng(seed)
    base = rng.lognormal(-2.5, 0.5, (n, 1, 1))
    shape = np.concatenate([np.full(6, 0.1), np.hanning(16) + 0.2, np.full(2, 0.1)])[None, None, :]
    demand = rng.poisson(base * shape * 40, (n, d, 24)) / 40.0
    status = np.zeros((n, d, 24), np.int8)
    for i in range(n):  # evening stockouts on ~30% of days
        so_days = rng.random(d) < 0.3
        start = rng.integers(14, 20, d)
        for dd in np.flatnonzero(so_days):
            status[i, dd, start[dd]:22] = 1
    sales = np.where(status == 1, 0.0, demand).astype(np.float32)
    z = np.zeros((n, d), np.float32)
    ids = np.arange(n)
    return Cube(
        store_id=ids, product_id=ids, city_id=ids % 3, management_group_id=ids % 2, first_category_id=ids % 4,
        second_category_id=ids % 5, third_category_id=ids % 6, volume_tier=np.array(["A", "B", "C"])[ids % 3],
        stockout_tier=np.array(["Low", "Medium", "High"])[ids % 3], sales=sales, status=status,
        sale_amount=sales.sum(2), discount=z + 1, activity_flag=z, holiday_flag=z, precpt=z, avg_temperature=z + 20,
        avg_humidity=z + 50, avg_wind_level=z + 1, stock_hour6_22_cnt=status[:, :, 6:22].sum(2).astype(np.float32),
        dow=(np.arange(d) % 7).astype(np.int8),
    )


def test_metric_formulas():
    y, p = np.array([1.0, 2.0, 3.0]), np.array([2.0, 2.0, 1.0])
    assert wape(y, p) == pytest.approx(3 / 6)
    assert wpe(y, p) == pytest.approx(-1 / 6)
    assert mae(y, p) == pytest.approx(1.0)
    assert np.isnan(wape([0, 0], [1, 1]))


def test_masking_only_hits_eligible_window_days_and_hides_truth():
    cube = synthetic_cube()
    y, so = F.window(cube)
    lib = EpisodeLibrary.build(cube, last_day=69, min_episodes=5)
    eligible = ~so.any(2)
    days = np.arange(56, 70)
    mask = lib.generate(eligible, days, seed=2000)
    assert mask.any()
    assert not mask[:, :56].any() and not mask[:, 70:].any()
    assert not (mask & so).any(), "never mask an already-censored hour"
    assert eligible[mask.any(2)].all()
    ym, sm = apply_mask(y, so, mask)
    assert (ym[mask] == 0).all() and sm[mask].all()
    assert (ym[~mask] == y[~mask]).all() and (sm[~mask] == so[~mask]).all()
    assert (lib.generate(eligible, days, seed=2000) == mask).all(), "seeded masks are reproducible"
    assert not (lib.generate(eligible, days, seed=2001) == mask).all()


def test_loo_ratio_excludes_target_hour():
    cube = synthetic_cube(n=5)
    prof = F.fit_profiles(cube)
    y, so = F.window(cube)
    arrs = dict(F.feature_arrays(cube, prof, y, so))
    r = arrs["loo_level_ratio"]
    y2 = y.copy()
    i, d = 0, 3
    h = int(np.flatnonzero(~so[i, d])[0])
    y2[i, d, h] += 100.0  # change only the target hour
    r2 = dict(F.feature_arrays(cube, prof, y2, so))["loo_level_ratio"]
    assert r2[i, d, h] == pytest.approx(r[i, d, h], nan_ok=True)
    other = int(np.flatnonzero(~so[i, d])[1])
    assert r2[i, d, other] != pytest.approx(r[i, d, other])


def test_features_do_not_use_future_days():
    cube = synthetic_cube(n=5)
    prof = F.fit_profiles(cube)
    y, so = F.window(cube)
    base = dict(F.feature_arrays(cube, prof, y, so))
    y2 = y.copy()
    y2[:, 40:] *= 7  # perturb the future
    pert = dict(F.feature_arrays(cube, prof, y2, so))
    for name in ("prev_day_same_hour", "same_hour_mean7", "loo_level_ratio"):
        np.testing.assert_array_equal(np.nan_to_num(base[name][:, :40]), np.nan_to_num(pert[name][:, :40]))


def test_recovery_never_below_observed_and_masked_eval_shapes():
    cube = synthetic_cube()
    prof = F.fit_profiles(cube)
    y, so = F.window(cube)
    for m in (SeasonalProfile(), TobitRecovery().fit(cube, prof, y, so)):
        rec_part, daily = recover_natural(m, cube, prof, y, so)
        assert (daily >= cube.sale_amount - 1e-6).all()
        lib = EpisodeLibrary.build(cube, min_episodes=5)
        mask = lib.generate(~so.any(2), np.arange(56, 70), 2000)
        r = masked_evaluation(m, cube, prof, y, so, mask)
        assert len(r["hour_true"]) == mask.sum() and (r["hour_pred"] >= 0).all()
        np.testing.assert_allclose(r["day_pred"] - r["day_rec"], r["day_observed_part"])


def test_tobit_recovers_censored_demand_better_than_zero():
    cube = synthetic_cube(n=80)
    prof = F.fit_profiles(cube)
    y, so = F.window(cube)
    t = TobitRecovery().fit(cube, prof, y, so)
    assert t.fit_info_["converged"]
    lib = EpisodeLibrary.build(cube, min_episodes=5)
    mask = lib.generate(~so.any(2), np.arange(56, 70), 2000)
    r = masked_evaluation(t, cube, prof, y, so, mask)
    assert wape(r["hour_true"], r["hour_pred"]) < wape(r["hour_true"], np.zeros_like(r["hour_true"]))


def test_conformal_coverage_on_exchangeable_data():
    rng = np.random.default_rng(0)
    rec = rng.gamma(2, 1, 4000)
    obs = rng.gamma(2, 1, 4000)
    truth = obs + rec * rng.lognormal(0, 0.4, 4000)
    yhat = obs + rec
    c = Conformal().fit(truth[:2000], yhat[:2000], rec[:2000])
    lo, hi = c.interval(yhat[2000:], rec[2000:], obs[2000:])
    assert 0.87 <= coverage(truth[2000:], lo, hi) <= 0.93
    assert (lo >= obs[2000:] - 1e-12).all()
    labels = c.confidence(np.array([0.0, 1e9]))
    assert labels.tolist() == ["HIGH", "LOW"]


def test_tobit_ignores_uninformative_zero_sale_stockout_hours():
    cube = synthetic_cube(n=40)
    prof = F.fit_profiles(cube)
    y, so = F.window(cube)
    t = TobitRecovery().fit(cube, prof, y, so)
    # synthetic stockout hours have zero sales -> no right-censored rows should enter the likelihood
    assert t.fit_info_["share_right_censored"] == 0.0
    lib = EpisodeLibrary.build(cube, min_episodes=5)
    mask = lib.generate(~so.any(2), np.arange(56, 70), 2000)
    r = masked_evaluation(t, cube, prof, y, so, mask)
    assert abs(wpe(r["day_true"], r["day_pred"])) < 0.25
