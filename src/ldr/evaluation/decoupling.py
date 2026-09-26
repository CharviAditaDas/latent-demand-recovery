"""Decoupling Score rho_DS (FreshRetailNet-50K paper, Eq. 6).

    rho_DS = sum_{i in P} w_i * Pearson(SR_i, d_i),   w_i = mu_i / sum_j mu_j

The paper leaves the time resolution, filtering and missing-value rules unspecified.
The defaults below reproduce the authors' reference implementation
(github.com/Dingdong-Inc/frn-50k-baseline @ 8af694a, ``evaluation_decoupling``).
Each such choice is an explicit parameter and is documented in docs/metrics/decoupling_score.md.
Status: PROPOSED (D-010). The reference-implementation details await owner approval.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import polars as pl


@dataclass(frozen=True)
class DecouplingSpec:
    pair_keys: tuple[str, ...] = ("store_id", "product_id")
    extra_group_keys: tuple[str, ...] = ("holiday_flag",)  # ref impl: correlate within (pair, holiday_flag)
    sr_col: str = "stock_hour6_22_cnt"  # daily stockout-hour count 06:00-21:59; Pearson is scale-invariant, so count == ratio
    demand_col: str = "recovered_daily_demand"
    observed_col: str = "sale_amount"  # observed daily sales, used for mu_i
    stockout_days_only: bool = True  # ref impl: correlation over days with SR > 0
    min_unique_sr: int = 4  # ref impl: keep groups with nunique(SR) > 3
    mu_on_non_stockout_days: bool = True  # ref impl: mu_i = mean observed sales on days with SR == 0
    nan_policy: str = "reference"  # "reference": undefined Pearson -> 0 in numerator, weight kept in denominator
    #                                "renormalize": drop undefined groups from numerator and denominator

    def as_dict(self) -> dict:
        return asdict(self)


def decoupling_components(df: pl.DataFrame, spec: DecouplingSpec = DecouplingSpec()) -> pl.DataFrame:
    """Per-group Pearson correlations and weights (one row per pair x extra-group)."""
    pk = list(spec.pair_keys)
    gk = pk + list(spec.extra_group_keys)
    sr, d, obs = pl.col(spec.sr_col), pl.col(spec.demand_col), pl.col(spec.observed_col)

    mu_src = df.filter(sr == 0) if spec.mu_on_non_stockout_days else df
    mu = mu_src.group_by(pk).agg(obs.mean().alias("mu"))

    corr_src = df.filter(sr > 0) if spec.stockout_days_only else df
    grp = corr_src.group_by(gk).agg(
        pl.len().alias("n_days"),
        sr.n_unique().alias("n_unique_sr"),
        pl.corr(spec.sr_col, spec.demand_col, method="pearson").alias("pearson"),
        d.std().alias("demand_std"),
        sr.cast(pl.Float64).std().alias("sr_std"),
    )
    grp = grp.filter(pl.col("n_unique_sr") >= spec.min_unique_sr)
    # Pearson is undefined when either series has zero variance; make that explicit (never inf).
    grp = grp.with_columns(
        pl.when((pl.col("demand_std") > 0) & (pl.col("sr_std") > 0) & pl.col("pearson").is_finite())
        .then(pl.col("pearson"))
        .otherwise(None)
        .alias("pearson")
    )
    # Inner join: groups whose pair has no mu (e.g. no non-stockout day) are excluded, as in the ref impl.
    return grp.join(mu, on=pk, how="inner").sort(gk)


def decoupling_score(df: pl.DataFrame, spec: DecouplingSpec = DecouplingSpec()) -> dict:
    """Weighted decoupling score. Closer to 0 = better decoupling (paper Sec. 5.2).

    Returns the score plus the diagnostics needed to audit it.
    """
    comp = decoupling_components(df, spec)
    defined = comp.filter(pl.col("pearson").is_not_null())
    num = float((defined["pearson"] * defined["mu"]).sum()) if defined.height else 0.0
    if spec.nan_policy == "reference":
        den = float(comp["mu"].sum()) if comp.height else 0.0
    elif spec.nan_policy == "renormalize":
        den = float(defined["mu"].sum()) if defined.height else 0.0
    else:
        raise ValueError(f"unknown nan_policy {spec.nan_policy!r}")
    score = num / den if den > 0 else float("nan")
    return {
        "rho_ds": score,
        "n_groups": comp.height,
        "n_groups_undefined_pearson": comp.height - defined.height,
        "undefined_weight_share": (float(comp.filter(pl.col("pearson").is_null())["mu"].sum()) / float(comp["mu"].sum()))
        if comp.height and float(comp["mu"].sum()) > 0
        else float("nan"),
        "n_pairs": comp.select(list(spec.pair_keys)).unique().height,
        "spec": spec.as_dict(),
    }
