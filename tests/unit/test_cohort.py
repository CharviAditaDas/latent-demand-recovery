import numpy as np
import polars as pl
import pytest

from ldr.cohort.selection import Criteria, representativeness, select_cohort, systematic_sample, tvd
from ldr.cohort.tiers import abc_tiers, natural_breaks, stockout_tiers


def test_abc_tiers_follow_cumulative_share():
    v = np.array([50, 30, 10, 5, 3, 2], float)  # cumulative before: 0, .5, .8, .9, .95, .98
    lab, thr = abc_tiers(v)
    assert lab.tolist() == ["A", "A", "B", "B", "C", "C"]
    assert thr["A_min_volume"] == 30 and thr["B_min_volume"] == 5


def test_abc_is_not_equal_thirds_on_skewed_data():
    rng = np.random.default_rng(0)
    v = rng.lognormal(0, 1.5, 3000)
    lab, _ = abc_tiers(v)
    shares = {k: (lab == k).mean() for k in "ABC"}
    assert shares["A"] < 0.33 and shares["C"] > 0.33


def test_natural_breaks_separates_clusters():
    x = np.concatenate([np.full(50, 0.05), np.full(30, 0.3), np.full(20, 0.7)])
    cls, b = natural_breaks(x, 3)
    assert (cls[:50] == 0).all() and (cls[50:80] == 1).all() and (cls[80:] == 2).all()
    assert 0.05 < b[0] < 0.3 < b[1] < 0.7


def test_stockout_tiers_deterministic():
    x = np.random.default_rng(1).beta(2, 8, 1000)
    a, _ = stockout_tiers(x)
    b, _ = stockout_tiers(x)
    assert (a == b).all()


def _pop(n=4000, seed=0):
    rng = np.random.default_rng(seed)
    vol = rng.lognormal(0, 1, n)
    so = rng.beta(2, 8, n)
    lab, _ = abc_tiers(vol)
    st, _ = stockout_tiers(so)
    return pl.DataFrame({
        "store_id": np.arange(n) // 10, "product_id": np.arange(n) % 10 + np.arange(n) // 10 * 100,
        "city_id": rng.integers(0, 5, n), "first_category_id": rng.integers(0, 8, n),
        "trn_total_sales": vol * 56, "log_trn_mean_sales": np.log1p(vol), "trn_so_share_window": so,
        "trn_observable_day_share": rng.random(n), "volume_tier": lab.tolist(), "stockout_tier": st.tolist(),
    })


def test_systematic_sample_reproducible_and_self_weighting():
    pop = _pop()
    a = systematic_sample(pop, 500, 1000)
    b = systematic_sample(pop, 500, 1000)
    c = systematic_sample(pop, 500, 1001)
    assert a.select("store_id", "product_id").equals(b.select("store_id", "product_id"))
    assert not a.select("store_id", "product_id").equals(c.select("store_id", "product_id"))
    assert a.height == 500 and a.select("store_id", "product_id").is_unique().all()
    assert (a["design_weight"] == pop.height / 500).all()


def test_sample_is_representative_of_tiers():
    pop = _pop()
    s = systematic_sample(pop, 800, 1000)
    rep = representativeness(pop, s)
    assert rep["tvd"]["volume_tier"] < 0.02 and rep["tvd"]["stockout_tier"] < 0.02


def test_tvd_identical_is_zero():
    s = pl.Series("x", [1, 2, 2, 3])
    assert tvd(s, s) == pytest.approx(0.0)


def test_select_picks_smallest_passing_size():
    pop = _pop(6000)
    cohort, results = select_cohort(pop, sizes=(1000, 2000), crit=Criteria(min_cell=5))
    passing = [r["n"] for r in results if r["passes"]]
    assert cohort.height == min(passing)
