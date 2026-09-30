"""Diagnostic population profiling (decision-resolution gate; no modelling).

Processes the dataset in store-id chunks so peak memory stays low (a few hundred MB).
Produces aggregate diagnostics plus a compact per-series and per-date summary that the
decision-evidence analyses consume.

Test-isolation stance: volume / sales-distribution statistics are computed on the
``train`` file only. For the ``eval`` file only structural, validity, stock-status and
observability information is summarised (needed to judge split viability, D-001).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

HOURS = 24
LIST_COLS = ("hours_sale", "hours_stock_status")
ID_COLS = (
    "city_id",
    "store_id",
    "management_group_id",
    "first_category_id",
    "second_category_id",
    "third_category_id",
    "product_id",
)
SCALAR_COLS = (
    "sale_amount",
    "stock_hour6_22_cnt",
    "discount",
    "holiday_flag",
    "activity_flag",
    "precpt",
    "avg_temperature",
    "avg_humidity",
    "avg_wind_level",
)


# --------------------------------------------------------------------------- scalar checks


def scalar_quality(path: Path) -> dict:
    """Null counts, domains and ranges of scalar columns (lazy scan; no list columns)."""
    lf = pl.scan_parquet(path)
    cols = list(ID_COLS) + ["dt"] + list(SCALAR_COLS)
    nulls = lf.select([pl.col(c).null_count().alias(c) for c in cols]).collect().row(0, named=True)
    list_nulls = lf.select([pl.col(c).is_null().sum().alias(c) for c in LIST_COLS]).collect().row(0, named=True)

    def q(c: str) -> dict:
        s = lf.select(
            pl.col(c).min().alias("min"),
            pl.col(c).max().alias("max"),
            pl.col(c).mean().alias("mean"),
            pl.col(c).quantile(0.01).alias("p01"),
            pl.col(c).quantile(0.5).alias("p50"),
            pl.col(c).quantile(0.99).alias("p99"),
            pl.col(c).is_nan().sum().alias("nan") if c not in ("stock_hour6_22_cnt", "holiday_flag", "activity_flag") else pl.lit(0).alias("nan"),
        ).collect().row(0, named=True)
        return {k: (float(v) if v is not None else None) for k, v in s.items()}

    ranges = {c: q(c) for c in SCALAR_COLS}
    domains = {}
    for c in ("holiday_flag", "activity_flag", "stock_hour6_22_cnt"):
        vc = lf.group_by(c).len().sort(c).collect()
        domains[c] = {str(k): int(v) for k, v in vc.iter_rows()}
    checks = lf.select(
        (pl.col("sale_amount") < 0).sum().alias("sale_amount_negative"),
        ((pl.col("discount") <= 0) | (pl.col("discount") > 1)).sum().alias("discount_outside_(0,1]"),
        (pl.col("discount") < 1).sum().alias("discount_lt_1_rows"),
        (pl.col("precpt") < 0).sum().alias("precpt_negative"),
        ((pl.col("avg_humidity") < 0) | (pl.col("avg_humidity") > 100)).sum().alias("humidity_outside_[0,100]"),
        (pl.col("avg_wind_level") < 0).sum().alias("wind_negative"),
    ).collect().row(0, named=True)
    date_parse_fail = lf.select(
        pl.col("dt").str.to_date("%Y-%m-%d", strict=False).is_null().sum()
    ).collect().item()
    return {
        "nulls": {**nulls, **list_nulls},
        "ranges": ranges,
        "domains": domains,
        "checks": {k: int(v) for k, v in checks.items()},
        "dt_parse_failures": int(date_parse_fail),
    }


def id_consistency(train: Path, eval_: Path) -> dict:
    """Hierarchy consistency and train/eval series alignment."""
    cols = list(ID_COLS) + ["dt"]
    lf = pl.concat([pl.scan_parquet(train).select(cols), pl.scan_parquet(eval_).select(cols)])
    out = {}
    out["store_to_city_max_nunique"] = int(lf.group_by("store_id").agg(pl.col("city_id").n_unique().alias("n")).select(pl.col("n").max()).collect().item())
    for c in ("third_category_id", "second_category_id", "first_category_id", "management_group_id"):
        out[f"product_to_{c}_max_nunique"] = int(
            lf.group_by("product_id").agg(pl.col(c).n_unique().alias("n")).select(pl.col("n").max()).collect().item()
        )
    out["n_cities"] = int(lf.select(pl.col("city_id").n_unique()).collect().item())
    out["n_stores"] = int(lf.select(pl.col("store_id").n_unique()).collect().item())
    out["n_products"] = int(lf.select(pl.col("product_id").n_unique()).collect().item())
    for c in ("management_group_id", "first_category_id", "second_category_id", "third_category_id"):
        out[f"n_{c}"] = int(lf.select(pl.col(c).n_unique()).collect().item())
    tr = pl.scan_parquet(train).select("store_id", "product_id").unique().collect()
    ev = pl.scan_parquet(eval_).select("store_id", "product_id").unique().collect()
    out["series_train"] = tr.height
    out["series_eval"] = ev.height
    out["series_in_both"] = tr.join(ev, on=["store_id", "product_id"], how="inner").height
    # Is weather city-level? max distinct precipitation values within a (city, date).
    w = pl.scan_parquet(train).group_by("city_id", "dt").agg(
        pl.col("precpt").n_unique().alias("n_precpt"), pl.col("avg_temperature").n_unique().alias("n_temp")
    )
    out["weather_max_distinct_precpt_per_city_day"] = int(w.select(pl.col("n_precpt").max()).collect().item())
    out["weather_max_distinct_temp_per_city_day"] = int(w.select(pl.col("n_temp").max()).collect().item())
    return out


# --------------------------------------------------------------------------- chunked hourly profiling


@dataclass
class Accumulator:
    status_values: Counter = field(default_factory=Counter)
    sale_invalid_elems: Counter = field(default_factory=Counter)  # by split
    malformed_rows: Counter = field(default_factory=Counter)
    rows: Counter = field(default_factory=Counter)
    valid_days: Counter = field(default_factory=Counter)
    observable_days: Counter = field(default_factory=Counter)
    so_hours_hist: dict = field(default_factory=lambda: {"train": np.zeros(HOURS + 1, np.int64), "eval": np.zeros(HOURS + 1, np.int64)})
    hour_so: dict = field(default_factory=lambda: {"train": np.zeros(HOURS, np.int64), "eval": np.zeros(HOURS, np.int64)})
    hour_valid: dict = field(default_factory=lambda: {"train": np.zeros(HOURS, np.int64), "eval": np.zeros(HOURS, np.int64)})
    hour_sales_instock: np.ndarray = field(default_factory=lambda: np.zeros(HOURS))  # train only
    hour_n_instock: np.ndarray = field(default_factory=lambda: np.zeros(HOURS, np.int64))
    cnt_match: Counter = field(default_factory=Counter)  # window -> matches (valid rows)
    cnt_rows_checked: int = 0
    cnt_mismatch_examples: list = field(default_factory=list)
    sales_in_so_hours: Counter = field(default_factory=Counter)  # split -> count(status=1 & sale>0)
    sales_in_so_sum: Counter = field(default_factory=Counter)
    so_hours_total: Counter = field(default_factory=Counter)
    zero_sale_instock: Counter = field(default_factory=Counter)
    instock_hours_total: Counter = field(default_factory=Counter)
    daily_sum_absdiff_gt_tol: Counter = field(default_factory=Counter)
    daily_sum_max_absdiff: float = 0.0
    ep_duration: Counter = field(default_factory=Counter)
    ep_start_hour: Counter = field(default_factory=Counter)
    ep_cross_midnight: int = 0
    ep_total: int = 0
    ep_boundary_censored: int = 0
    ep_duration_within_6_21: Counter = field(default_factory=Counter)


def _to_matrix(df: pl.DataFrame, col: str, dtype) -> tuple[np.ndarray, np.ndarray]:
    """List column -> (N x 24) matrix; rows with null/wrong-length lists are flagged malformed."""
    lens = df[col].list.len().fill_null(-1).to_numpy()
    ok = lens == HOURS
    mat = np.full((df.height, HOURS), np.nan, dtype=np.float64)
    if ok.any():
        sub = df.filter(pl.Series(ok))[col].cast(pl.List(pl.Float64)).list.to_array(HOURS).to_numpy()
        mat[ok] = sub
    return mat.astype(dtype, copy=False), ~ok


def _runs(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Start indices and lengths of runs of True in a 1-D bool array."""
    d = np.diff(np.concatenate(([0], x.view(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    return starts, ends - starts


def profile_chunk(df: pl.DataFrame, acc: Accumulator, date0: date, n_dates: int, tol: float) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Profile one chunk (rows sorted by store, product, dt). Returns (series_summary, date_rows)."""
    df = df.sort("store_id", "product_id", "dt")
    S, mal_s = _to_matrix(df, "hours_sale", np.float64)
    K, mal_k = _to_matrix(df, "hours_stock_status", np.float64)
    malformed = mal_s | mal_k
    split = df["split"].to_numpy()
    is_tr = split == "train"

    # status domain (raw values incl. anything anomalous)
    vals, cnts = np.unique(K[~malformed], return_counts=True)
    for v, c in zip(vals, cnts):
        acc.status_values["nan" if np.isnan(v) else str(int(v) if float(v).is_integer() else v)] += int(c)

    sale_bad = ~np.isfinite(S) | (S < 0)
    stat_bad = ~np.isin(K, (0.0, 1.0))
    day_valid = (~malformed) & (sale_bad.sum(1) == 0) & (stat_bad.sum(1) == 0)
    so = K == 1.0
    so24 = so.sum(1)
    so_6_21 = so[:, 6:22].sum(1)
    so_6_22 = so[:, 6:23].sum(1)
    observable = day_valid & (so24 == 0)

    cnt = df["stock_hour6_22_cnt"].to_numpy()
    acc.cnt_rows_checked += int(day_valid.sum())
    for name, arr in (("idx6_21", so_6_21), ("idx6_22", so_6_22), ("idx0_23", so24)):
        acc.cnt_match[name] += int((day_valid & (arr == cnt)).sum())
    mism = day_valid & (so_6_21 != cnt)
    if mism.any() and len(acc.cnt_mismatch_examples) < 20:
        idx = np.flatnonzero(mism)[: 20 - len(acc.cnt_mismatch_examples)]
        for i in idx:
            acc.cnt_mismatch_examples.append(
                {"store_id": int(df["store_id"][i]), "product_id": int(df["product_id"][i]), "dt": df["dt"][i],
                 "stock_hour6_22_cnt": int(cnt[i]), "sum_status_6_21": int(so_6_21[i]), "status": K[i].tolist()}
            )

    daily_sum = np.where(malformed, np.nan, np.nansum(S, 1))
    absdiff = np.abs(daily_sum - df["sale_amount"].to_numpy())
    with np.errstate(invalid="ignore"):
        acc.daily_sum_max_absdiff = float(max(acc.daily_sum_max_absdiff, np.nanmax(absdiff) if np.isfinite(absdiff).any() else 0.0))

    for sp, m in (("train", is_tr), ("eval", ~is_tr)):
        acc.rows[sp] += int(m.sum())
        acc.malformed_rows[sp] += int((m & malformed).sum())
        acc.sale_invalid_elems[sp] += int(sale_bad[m & ~malformed].sum())
        mv = m & day_valid
        acc.valid_days[sp] += int(mv.sum())
        acc.observable_days[sp] += int((m & observable).sum())
        acc.so_hours_hist[sp] += np.bincount(so24[mv], minlength=HOURS + 1)[: HOURS + 1]
        acc.hour_so[sp] += so[mv].sum(0)
        acc.hour_valid[sp] += mv.sum()
        acc.sales_in_so_hours[sp] += int((so[mv] & (S[mv] > 0)).sum())
        acc.sales_in_so_sum[sp] += float(np.where(so[mv], S[mv], 0).sum())
        acc.so_hours_total[sp] += int(so[mv].sum())
        instock = (K[mv] == 0.0)
        acc.zero_sale_instock[sp] += int((instock & (S[mv] == 0)).sum())
        acc.instock_hours_total[sp] += int(instock.sum())
        with np.errstate(invalid="ignore"):
            acc.daily_sum_absdiff_gt_tol[sp] += int((m & (absdiff > tol)).sum())
    mt = is_tr & day_valid
    inst = (K[mt] == 0.0)
    acc.hour_sales_instock += np.where(inst, S[mt], 0).sum(0)
    acc.hour_n_instock += inst.sum(0)

    # ---- per-day frame for series/date aggregation
    dts = df["dt"].str.to_date("%Y-%m-%d")
    day_idx = (dts - date0).dt.total_days().to_numpy()
    day = df.select(list(ID_COLS) + ["dt", "split", "sale_amount", "discount", "activity_flag", "holiday_flag"]).with_columns(
        pl.Series("day_idx", day_idx),
        pl.Series("malformed", malformed),
        pl.Series("day_valid", day_valid),
        pl.Series("observable", observable),
        pl.Series("so24", so24),
        pl.Series("so_6_21", so_6_21),
    )

    # ---- stockout episodes per series across consecutive days (break at gaps / invalid days)
    keys = (df["store_id"].to_numpy().astype(np.int64) << 32) | df["product_id"].to_numpy().astype(np.int64)
    bounds = np.flatnonzero(np.diff(keys)) + 1
    starts_rows = np.concatenate(([0], bounds))
    ends_rows = np.concatenate((bounds, [df.height]))
    ep_n = np.zeros(len(starts_rows), np.int64)
    ep_mean = np.full(len(starts_rows), np.nan)
    for j, (a, b) in enumerate(zip(starts_rows, ends_rows)):
        di = day_idx[a:b]
        seq = np.zeros((n_dates, HOURS), bool)
        valid_seq = np.zeros((n_dates, HOURS), bool)
        vrows = day_valid[a:b]
        seq[di[vrows]] = so[a:b][vrows]
        valid_seq[di[vrows]] = True
        flat = seq.ravel()
        st, ln = _runs(flat)
        if len(st) == 0:
            ep_n[j] = 0
            continue
        vflat = valid_seq.ravel()
        end = st + ln - 1
        left_c = (st == 0) | ~np.concatenate(([False], vflat))[st]  # preceded by invalid/missing or start
        right_c = (end == flat.size - 1) | ~np.concatenate((vflat, [False]))[end + 1]
        cross = (st // HOURS) != (end // HOURS)
        acc.ep_total += len(st)
        acc.ep_cross_midnight += int(cross.sum())
        acc.ep_boundary_censored += int((left_c | right_c).sum())
        acc.ep_duration.update(ln.tolist())
        acc.ep_start_hour.update((st % HOURS).tolist())
        ep_n[j] = len(st)
        ep_mean[j] = float(ln.mean())
        # episodes restricted to the 06:00-21:59 window (per day), for reference
        win = np.concatenate((seq[:, 6:22], np.zeros((n_dates, 1), bool)), axis=1).ravel()
        _, l2 = _runs(win)
        acc.ep_duration_within_6_21.update(l2.tolist())

    # ---- series summary
    tr = pl.col("split") == "train"
    ev = pl.col("split") == "eval"
    series = (
        day.group_by("store_id", "product_id", maintain_order=True)
        .agg(
            *[pl.col(c).first().alias(c) for c in ID_COLS if c not in ("store_id", "product_id")],
            *[pl.col(c).n_unique().alias(f"nuniq_{c}") for c in ("city_id", "first_category_id", "third_category_id")],
            tr.sum().alias("n_train_days"),
            ev.sum().alias("n_eval_days"),
            pl.col("day_idx").n_unique().alias("n_dates"),
            pl.col("day_idx").min().alias("min_day_idx"),
            pl.col("day_idx").max().alias("max_day_idx"),
            pl.col("malformed").sum().alias("n_malformed_days"),
            (~pl.col("day_valid")).sum().alias("n_invalid_days"),
            # train-only demand/sales statistics
            pl.col("sale_amount").filter(tr).mean().alias("tr_mean_sales"),
            pl.col("sale_amount").filter(tr).median().alias("tr_median_sales"),
            pl.col("sale_amount").filter(tr).std().alias("tr_std_sales"),
            pl.col("sale_amount").filter(tr).sum().alias("tr_total_sales"),
            (pl.col("sale_amount").filter(tr) == 0).mean().alias("tr_zero_sale_day_share"),
            pl.col("sale_amount").filter(tr & pl.col("observable")).mean().alias("tr_mean_sales_observable_days"),
            pl.col("sale_amount").filter(tr & (pl.col("so_6_21") == 0) & pl.col("day_valid")).mean().alias("tr_mean_sales_no_so_6_21"),
            (pl.col("so24").filter(tr & pl.col("day_valid")).sum() / (24 * (tr & pl.col("day_valid")).sum())).alias("tr_so_hour_share_24h"),
            (pl.col("so_6_21").filter(tr & pl.col("day_valid")).sum() / (16 * (tr & pl.col("day_valid")).sum())).alias("tr_so_hour_share_6_21"),
            (pl.col("so24").filter(tr & pl.col("day_valid")) > 0).mean().alias("tr_stockout_day_share"),
            pl.col("observable").filter(tr).sum().alias("tr_observable_days"),
            pl.col("observable").filter(ev).sum().alias("ev_observable_days"),
            (pl.col("so24").filter(ev & pl.col("day_valid")).sum() / (24 * (ev & pl.col("day_valid")).sum())).alias("ev_so_hour_share_24h"),
            pl.col("activity_flag").filter(tr).mean().alias("tr_activity_share"),
            (pl.col("discount").filter(tr) < 1).mean().alias("tr_discount_day_share"),
        )
        .with_columns(pl.Series("n_stockout_episodes", ep_n), pl.Series("mean_episode_hours", ep_mean))
    )
    # observability bitmask over all dates: '1' observable, '0' not observable, '-' missing row
    masks = []
    obs_by_row = observable
    for a, b in zip(starts_rows, ends_rows):
        m = np.full(n_dates, "-", dtype="<U1")
        di = day_idx[a:b]
        m[di] = np.where(obs_by_row[a:b], "1", "0")
        masks.append("".join(m.tolist()))
    series = series.with_columns(pl.Series("observable_mask", masks))

    date_rows = day.select("day_idx", "dt", "split", "day_valid", "observable", "so24", "holiday_flag", "activity_flag",
                           pl.when(pl.col("split") == "train").then(pl.col("sale_amount")).otherwise(None).alias("sale_amount_train_only"))
    return series, date_rows


def run_profile(train: Path, eval_: Path, n_chunks: int = 10, tol: float = 1e-6, progress=print) -> dict:
    """Full diagnostic profile. Returns dict with aggregates and DataFrames."""
    dates = (
        pl.concat([pl.scan_parquet(train).select("dt"), pl.scan_parquet(eval_).select("dt")])
        .unique().sort("dt").collect()["dt"].str.to_date("%Y-%m-%d")
    )
    date0 = dates.min()
    n_dates = int((dates.max() - date0).days) + 1
    stores = (
        pl.concat([pl.scan_parquet(train).select("store_id"), pl.scan_parquet(eval_).select("store_id")])
        .unique().sort("store_id").collect()["store_id"].to_list()
    )
    chunks = np.array_split(np.array(stores), n_chunks)
    acc = Accumulator()
    series_parts, date_parts = [], []
    cols = list(ID_COLS) + ["dt", "sale_amount", "hours_sale", "stock_hour6_22_cnt", "hours_stock_status",
                            "discount", "holiday_flag", "activity_flag"]
    for i, ch in enumerate(chunks):
        ids = ch.tolist()
        df = pl.concat([
            pl.scan_parquet(train).select(cols).filter(pl.col("store_id").is_in(ids)).with_columns(pl.lit("train").alias("split")),
            pl.scan_parquet(eval_).select(cols).filter(pl.col("store_id").is_in(ids)).with_columns(pl.lit("eval").alias("split")),
        ]).collect()
        s, d = profile_chunk(df, acc, date0, n_dates, tol)
        series_parts.append(s)
        date_parts.append(
            d.group_by("day_idx", "dt", "split").agg(
                pl.len().alias("rows"),
                pl.col("day_valid").sum().alias("valid_days"),
                pl.col("observable").sum().alias("observable_days"),
                pl.col("so24").sum().alias("so_hours"),
                pl.col("holiday_flag").sum().alias("holiday_rows"),
                pl.col("activity_flag").sum().alias("activity_rows"),
                pl.col("sale_amount_train_only").sum().alias("sales_sum_train_only"),
            )
        )
        progress(f"chunk {i + 1}/{n_chunks}: {df.height} rows")
        del df
    series = pl.concat(series_parts)
    per_date = (
        pl.concat(date_parts).group_by("day_idx", "dt", "split").agg(pl.all().sum()).sort("day_idx")
        .with_columns(pl.col("dt").str.to_date("%Y-%m-%d").dt.weekday().alias("weekday"))
    )
    return {"acc": acc, "series": series, "per_date": per_date, "date0": str(date0), "n_dates": n_dates}


def accumulator_to_dict(acc: Accumulator) -> dict:
    def arr(a):
        return [int(x) if float(x).is_integer() else float(x) for x in a]

    return {
        "rows": dict(acc.rows),
        "malformed_rows": dict(acc.malformed_rows),
        "sale_invalid_elements": dict(acc.sale_invalid_elems),
        "valid_days": dict(acc.valid_days),
        "observable_days": dict(acc.observable_days),
        "hours_stock_status_value_counts": dict(acc.status_values),
        "stockout_hours_per_day_hist": {k: arr(v) for k, v in acc.so_hours_hist.items()},
        "stockout_rate_by_hour": {k: arr(acc.hour_so[k] / np.maximum(acc.hour_valid[k], 1)) for k in acc.hour_so},
        "train_mean_sales_by_hour_instock": arr(acc.hour_sales_instock / np.maximum(acc.hour_n_instock, 1)),
        "stock_hour6_22_cnt_consistency": {
            "valid_rows_checked": acc.cnt_rows_checked,
            "matches": dict(acc.cnt_match),
            "mismatch_examples_idx6_21": acc.cnt_mismatch_examples,
        },
        "sales_during_stockout_hours": {
            "hours_with_status1_and_sale_gt0": dict(acc.sales_in_so_hours),
            "sales_sum_in_status1_hours": {k: float(v) for k, v in acc.sales_in_so_sum.items()},
            "status1_hours_total": dict(acc.so_hours_total),
        },
        "instock_hours": {"zero_sale": dict(acc.zero_sale_instock), "total": dict(acc.instock_hours_total)},
        "sale_amount_vs_sum_hours_sale": {
            "rows_absdiff_gt_tol": dict(acc.daily_sum_absdiff_gt_tol),
            "max_absdiff": acc.daily_sum_max_absdiff,
        },
        "stockout_episodes": {
            "total": acc.ep_total,
            "cross_midnight": acc.ep_cross_midnight,
            "boundary_censored": acc.ep_boundary_censored,
            "duration_hours_hist": {str(k): v for k, v in sorted(acc.ep_duration.items())},
            "start_hour_hist": {str(k): v for k, v in sorted(acc.ep_start_hour.items())},
            "duration_within_6_21_hist": {str(k): v for k, v in sorted(acc.ep_duration_within_6_21.items())},
        },
    }
