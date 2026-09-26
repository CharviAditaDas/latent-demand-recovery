"""Synthetic tests for rho_DS (docs/metrics/decoupling_score.md)."""

import math

import numpy as np
import polars as pl
import pytest

from ldr.evaluation.decoupling import DecouplingSpec, decoupling_score


def _pair(store, product, sr, demand, sales=None, holiday=0):
    n = len(sr)
    return pl.DataFrame(
        {
            "store_id": [store] * n,
            "product_id": [product] * n,
            "holiday_flag": [holiday] * n if np.isscalar(holiday) else holiday,
            "stock_hour6_22_cnt": sr,
            "recovered_daily_demand": demand,
            "sale_amount": sales if sales is not None else demand,
        },
        schema_overrides={"recovered_daily_demand": pl.Float64, "sale_amount": pl.Float64},
    )


def _reference_numpy(df: pl.DataFrame) -> float:
    """Independent re-derivation of the reference-implementation logic, for cross-checking."""
    rows = df.to_dicts()
    pairs = {}
    for r in rows:
        pairs.setdefault((r["store_id"], r["product_id"]), []).append(r)
    num = den = 0.0
    for key, rs in pairs.items():
        non_so = [r["sale_amount"] for r in rs if r["stock_hour6_22_cnt"] == 0]
        if not non_so:
            continue
        mu = float(np.mean(non_so))
        for h in sorted({r["holiday_flag"] for r in rs}):
            g = [r for r in rs if r["holiday_flag"] == h and r["stock_hour6_22_cnt"] > 0]
            if len({r["stock_hour6_22_cnt"] for r in g}) <= 3:
                continue
            x = np.array([r["stock_hour6_22_cnt"] for r in g], float)
            y = np.array([r["recovered_daily_demand"] for r in g], float)
            c = np.nan if y.std() == 0 or x.std() == 0 else np.corrcoef(x, y)[0, 1]
            num += 0.0 if np.isnan(c) else c * mu
            den += mu
    return num / den if den > 0 else float("nan")


SO = [1, 2, 3, 4, 5, 6]  # six stockout days, six distinct SR values


def test_perfect_negative_coupling_is_minus_one():
    df = _pair(0, 0, SO + [0, 0], [10 - s for s in SO] + [8.0, 8.0])
    assert decoupling_score(df)["rho_ds"] == pytest.approx(-1.0)


def test_perfect_positive_coupling_is_plus_one():
    df = _pair(0, 0, SO + [0], [2.0 * s for s in SO] + [5.0])
    assert decoupling_score(df)["rho_ds"] == pytest.approx(1.0)


def test_weighting_by_mean_sales_on_non_stockout_days():
    # pair A: rho=-1, mu=3 ; pair B: rho=+1, mu=1 -> (-3 + 1) / 4 = -0.5
    a = _pair(0, 0, SO + [0, 0], [10.0 - s for s in SO] + [3.0, 3.0])
    b = _pair(0, 1, SO + [0], [float(s) for s in SO] + [1.0])
    r = decoupling_score(pl.concat([a, b]))
    assert r["rho_ds"] == pytest.approx(-0.5)
    assert r["n_pairs"] == 2


def test_sr_scale_invariance_count_vs_ratio():
    df = _pair(0, 0, SO + [0], [3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0])
    r_count = decoupling_score(df)["rho_ds"]
    df_ratio = df.with_columns((pl.col("stock_hour6_22_cnt") / 16).alias("stock_hour6_22_cnt"))
    # ratio != 0 only where count != 0, so filters are unchanged
    assert decoupling_score(df_ratio)["rho_ds"] == pytest.approx(r_count)


def test_groups_with_three_or_fewer_unique_sr_are_excluded():
    df = _pair(0, 0, [1, 1, 2, 3, 3, 0], [1.0, 2, 3, 4, 5, 2])
    r = decoupling_score(df)
    assert r["n_groups"] == 0 and math.isnan(r["rho_ds"])


def test_pair_without_non_stockout_day_is_excluded():
    a = _pair(0, 0, SO, [10.0 - s for s in SO])  # never SR == 0 -> mu undefined
    b = _pair(0, 1, SO + [0], [float(s) for s in SO] + [1.0])
    r = decoupling_score(pl.concat([a, b]))
    assert r["n_pairs"] == 1 and r["rho_ds"] == pytest.approx(1.0)


def test_zero_variance_demand_reference_vs_renormalize():
    # constant recovered demand -> Pearson undefined
    a = _pair(0, 0, SO + [0], [5.0] * 6 + [1.0])  # undefined, mu=1
    b = _pair(0, 1, SO + [0], [float(s) for s in SO] + [1.0])  # +1, mu=1
    df = pl.concat([a, b])
    ref = decoupling_score(df)
    assert ref["rho_ds"] == pytest.approx(0.5)  # (0 + 1) / (1 + 1)
    assert ref["n_groups_undefined_pearson"] == 1
    assert ref["undefined_weight_share"] == pytest.approx(0.5)
    ren = decoupling_score(df, DecouplingSpec(nan_policy="renormalize"))
    assert ren["rho_ds"] == pytest.approx(1.0)


def test_zero_total_weight_returns_nan():
    df = _pair(0, 0, SO + [0], [float(s) for s in SO] + [0.0], sales=[0.0] * 7)
    assert math.isnan(decoupling_score(df)["rho_ds"])


def test_holiday_split_produces_separate_groups():
    sr = SO + SO + [0]
    hol = [0] * 6 + [1] * 6 + [0]
    dem = [10.0 - s for s in SO] + [float(s) for s in SO] + [2.0]
    df = _pair(0, 0, sr, dem, holiday=hol)
    r = decoupling_score(df)
    assert r["n_groups"] == 2 and r["rho_ds"] == pytest.approx(0.0)  # (-1*mu + 1*mu) / 2mu
    r2 = decoupling_score(df, DecouplingSpec(extra_group_keys=()))
    assert r2["n_groups"] == 1


def test_matches_independent_reference_on_random_data():
    rng = np.random.default_rng(0)
    parts = []
    for p in range(40):
        n = 60
        sr = rng.integers(0, 17, n) * (rng.random(n) < 0.6)
        hol = (rng.random(n) < 0.2).astype(int)
        dem = np.maximum(0, rng.normal(5, 2, n) - 0.1 * sr * rng.random())
        parts.append(_pair(p // 8, p, sr.tolist(), dem.tolist(), sales=(dem * 0.9).tolist(), holiday=hol.tolist()))
    df = pl.concat(parts)
    assert decoupling_score(df)["rho_ds"] == pytest.approx(_reference_numpy(df), abs=1e-12)
