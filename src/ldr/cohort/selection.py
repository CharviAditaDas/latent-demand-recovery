"""Automated frozen-cohort selection (methodology v2 §6, D-006/D-007).

Implicit stratification + systematic sampling: sort the eligible population by
(volume tier, stockout tier, city, category, TRAIN volume, seeded random key) and take every
(N/n)-th series from a seeded random start. Allocation is proportional (self-weighting), so the
design weight is the constant N/n. Nothing here uses any model result.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import polars as pl

from ldr.cohort.tiers import STOCKOUT_LABELS, VOLUME_LABELS, abc_tiers, stockout_tiers

CANDIDATE_SIZES = (5000, 7000, 9000)
STRATA_COLS = ("volume_tier", "stockout_tier", "city_id", "first_category_id")
CONTINUOUS = ("log_trn_mean_sales", "trn_so_share_window", "trn_observable_day_share")
CATEGORICAL = ("volume_tier", "stockout_tier", "city_id", "first_category_id")


@dataclass(frozen=True)
class Criteria:
    smd_max: float = 0.10
    tvd_max: float = 0.05
    stability_cv_max: float = 0.02
    min_cell: int = 30
    memory_budget_gb: float = 2.5
    bytes_per_series: int = 90 * 16 * 4 * 12  # days x window hours x float32 x working arrays


def eligible_population(series: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame, dict]:
    """Complete series (D-020) + tiers on the eligible population. Returns (eligible, excluded)."""
    ok = (
        (pl.col("n_dates") == 97)
        & (pl.col("n_rows") == 97)
        & (pl.col("n_malformed_days") == 0)
        & (pl.col("n_invalid_days") == 0)
        & (pl.col("trn_valid_days") == 56)
    )
    elig = series.filter(ok)
    excl = series.filter(~ok).with_columns(pl.lit("incomplete series (D-020)").alias("reason"))
    vt, vthr = abc_tiers(elig["trn_total_sales"].to_numpy())
    st, sthr = stockout_tiers(elig["trn_so_share_window"].to_numpy())
    elig = elig.with_columns(
        pl.Series("volume_tier", vt.tolist()),
        pl.Series("stockout_tier", st.tolist()),
        pl.col("trn_mean_sales").log1p().alias("log_trn_mean_sales"),
    )
    return elig, excl, {"volume": vthr, "stockout": sthr}


def systematic_sample(pop: pl.DataFrame, n: int, seed: int) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    order_key = rng.random(pop.height)
    vt_rank = {v: i for i, v in enumerate(VOLUME_LABELS)}
    st_rank = {v: i for i, v in enumerate(STOCKOUT_LABELS)}
    df = pop.with_columns(
        pl.col("volume_tier").replace_strict(vt_rank, return_dtype=pl.Int8).alias("_vt"),
        pl.col("stockout_tier").replace_strict(st_rank, return_dtype=pl.Int8).alias("_st"),
        pl.Series("_u", order_key),
    ).sort(["_vt", "_st", "city_id", "first_category_id", "trn_total_sales", "_u"])
    N = df.height
    step = N / n
    start = rng.random() * step
    idx = np.floor(start + step * np.arange(n)).astype(int)
    idx = np.clip(idx, 0, N - 1)
    assert len(np.unique(idx)) == n, "systematic sample produced duplicates"
    return df[idx].drop("_vt", "_st", "_u").with_columns(pl.lit(N / n).alias("design_weight"))


def smd(a: np.ndarray, b: np.ndarray) -> float:
    s = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return float((a.mean() - b.mean()) / s) if s > 0 else 0.0


def tvd(pop: pl.Series, samp: pl.Series) -> float:
    p = pop.value_counts(normalize=True, name="p")
    s = samp.value_counts(normalize=True, name="s")
    j = p.join(s, on=pop.name, how="full", coalesce=True).fill_null(0)
    return float(0.5 * (j["p"] - j["s"]).abs().sum())


def representativeness(pop: pl.DataFrame, samp: pl.DataFrame) -> dict:
    out = {"smd": {}, "tvd": {}, "population": {}, "cohort": {}}
    for c in CONTINUOUS:
        a, b = samp[c].to_numpy(), pop[c].to_numpy()
        out["smd"][c] = smd(a, b)
        out["population"][c] = {"mean": float(b.mean()), "median": float(np.median(b))}
        out["cohort"][c] = {"mean": float(a.mean()), "median": float(np.median(a))}
    for c in CATEGORICAL:
        out["tvd"][c] = tvd(pop[c], samp[c])
        out["population"][c] = {str(k): v for k, v in pop[c].value_counts(normalize=True, name="share").sort(c).iter_rows()}
        out["cohort"][c] = {str(k): v for k, v in samp[c].value_counts(normalize=True, name="share").sort(c).iter_rows()}
    return out


def evaluate_size(pop: pl.DataFrame, n: int, main_seed: int, diag_seeds: list[int], crit: Criteria) -> dict:
    draws = [systematic_sample(pop, n, s) for s in [main_seed, *diag_seeds]]
    rep = representativeness(pop, draws[0])
    means = np.array([[d[c].mean() for c in CONTINUOUS] for d in draws])
    cv = means.std(axis=0, ddof=1) / np.abs(means.mean(axis=0))
    cells = draws[0].group_by("volume_tier", "stockout_tier").len()
    min_cell = int(cells["len"].min()) if cells.height == len(VOLUME_LABELS) * len(STOCKOUT_LABELS) else 0
    mem_gb = n * crit.bytes_per_series / 1e9
    checks = {
        "representativeness_smd": all(abs(v) <= crit.smd_max for v in rep["smd"].values()),
        "representativeness_tvd": all(v <= crit.tvd_max for v in rep["tvd"].values()),
        "stability_cv": bool((cv <= crit.stability_cv_max).all()),
        "min_cell_coverage": min_cell >= crit.min_cell,
        "feasibility_memory": mem_gb <= crit.memory_budget_gb,
    }
    return {
        "n": n,
        "passes": all(checks.values()),
        "checks": checks,
        "max_abs_smd": max(abs(v) for v in rep["smd"].values()),
        "max_tvd": max(rep["tvd"].values()),
        "stability_cv": {c: float(v) for c, v in zip(CONTINUOUS, cv)},
        "min_cell": min_cell,
        "estimated_working_set_gb": round(mem_gb, 3),
        "representativeness": rep,
        "_sample": draws[0],
    }


def select_cohort(pop: pl.DataFrame, main_seed: int = 1000, diag_seeds=tuple(range(8000, 8005)),
                  sizes=CANDIDATE_SIZES, crit: Criteria = Criteria()) -> tuple[pl.DataFrame, list[dict]]:
    """Evaluate every candidate size; choose the smallest that passes all predefined criteria."""
    results = [evaluate_size(pop, n, main_seed, list(diag_seeds), crit) for n in sorted(sizes)]
    chosen = next((r for r in results if r["passes"]), None)
    if chosen is None:
        raise RuntimeError("No candidate cohort size meets the predefined criteria; STOP and report.")
    return chosen["_sample"], results
