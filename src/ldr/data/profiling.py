"""Population profiling (methodology v2 §5). Diagnostic only; nothing here is modelling.

The dataset is processed in store-id chunks, so peak memory stays at a few hundred MB.

Test-isolation stance:
- Statistics that drive tiers or cohort selection use **TRAIN days only** (day index 0–55),
  in columns prefixed ``trn_``.
- Days 0–89 feed the descriptive DVS components only (``d90_``).
- For eval (days 90–96), only structural, validity and observability counts are summarised.
  No eval sales statistics are produced.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

from ldr.data.splits import TRAIN_DAYS, WINDOW_END, WINDOW_START

HOURS = 24
WIN = slice(WINDOW_START, WINDOW_END + 1)  # 06:00-21:59 -> indices 6..21
WIN_LEN = WINDOW_END - WINDOW_START + 1
LIB_LAST_DAY = 69  # TRAIN + VALIDATION days, used for episode diagnostics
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


def scalar_quality(path: Path, include_sales: bool = True) -> dict:
    """Null counts, domains and ranges of scalar columns (lazy scan; no list columns).

    With ``include_sales=False`` (the eval file), sales-distribution statistics are omitted.
    """
    lf = pl.scan_parquet(path)
    cols = list(ID_COLS) + ["dt"] + list(SCALAR_COLS)
    nulls = lf.select([pl.col(c).null_count().alias(c) for c in cols]).collect().row(0, named=True)
    list_nulls = lf.select([pl.col(c).is_null().sum().alias(c) for c in LIST_COLS]).collect().row(0, named=True)
    range_cols = [c for c in SCALAR_COLS if include_sales or c != "sale_amount"]

    def q(c: str) -> dict:
        is_int = c in ("stock_hour6_22_cnt", "holiday_flag", "activity_flag")
        s = lf.select(
            pl.col(c).min().alias("min"),
            pl.col(c).max().alias("max"),
            pl.col(c).mean().alias("mean"),
            pl.col(c).quantile(0.01).alias("p01"),
            pl.col(c).quantile(0.5).alias("p50"),
            pl.col(c).quantile(0.99).alias("p99"),
            (pl.lit(0) if is_int else pl.col(c).is_nan().sum()).alias("nan"),
        ).collect().row(0, named=True)
        return {k: (float(v) if v is not None else None) for k, v in s.items()}

    domains = {}
    for c in ("holiday_flag", "activity_flag", "stock_hour6_22_cnt"):
        vc = lf.group_by(c).len().sort(c).collect()
        domains[c] = {str(k): int(v) for k, v in vc.iter_rows()}
    checks = lf.select(
        (pl.col("sale_amount") < 0).sum().alias("sale_amount_negative"),
        pl.col("sale_amount").is_nan().sum().alias("sale_amount_nan"),
        ((pl.col("discount") <= 0) | (pl.col("discount") > 1)).sum().alias("discount_outside_(0,1]"),
        (pl.col("discount") < 1).sum().alias("discount_lt_1_rows"),
        (pl.col("precpt") < 0).sum().alias("precpt_negative"),
        ((pl.col("avg_humidity") < 0) | (pl.col("avg_humidity") > 100)).sum().alias("humidity_outside_[0,100]"),
        (pl.col("avg_wind_level") < 0).sum().alias("wind_negative"),
        (pl.col("stock_hour6_22_cnt") < 0).sum().alias("stock_cnt_negative"),
        (pl.col("stock_hour6_22_cnt") > 16).sum().alias("stock_cnt_gt_16"),
    ).collect().row(0, named=True)
    date_parse_fail = lf.select(pl.col("dt").str.to_date("%Y-%m-%d", strict=False).is_null().sum()).collect().item()
    return {
        "nulls": {**nulls, **list_nulls},
        "ranges": {c: q(c) for c in range_cols},
        "domains": domains,
        "checks": {k: int(v) for k, v in checks.items()},
        "dt_parse_failures": int(date_parse_fail),
        "sales_statistics_included": include_sales,
    }


def id_consistency(train: Path, eval_: Path) -> dict:
    """Hierarchy consistency, level counts and train/eval series alignment."""
    cols = list(ID_COLS) + ["dt"]
    lf = pl.concat([pl.scan_parquet(train).select(cols), pl.scan_parquet(eval_).select(cols)])
    out: dict = {}
    out["store_to_city_max_nunique"] = int(
        lf.group_by("store_id").agg(pl.col("city_id").n_unique().alias("n")).select(pl.col("n").max()).collect().item()
    )
    for c in ("third_category_id", "second_category_id", "first_category_id", "management_group_id"):
        out[f"product_to_{c}_max_nunique"] = int(
            lf.group_by("product_id").agg(pl.col(c).n_unique().alias("n")).select(pl.col("n").max()).collect().item()
        )
    for child, parent in (
        ("third_category_id", "second_category_id"),
        ("second_category_id", "first_category_id"),
        ("first_category_id", "management_group_id"),
    ):
        out[f"{child}_to_{parent}_max_nunique"] = int(
            lf.group_by(child).agg(pl.col(parent).n_unique().alias("n")).select(pl.col("n").max()).collect().item()
        )
    for c in ("city_id", "store_id", "product_id", "management_group_id", "first_category_id",
              "second_category_id", "third_category_id"):
        out[f"n_{c}"] = int(lf.select(pl.col(c).n_unique()).collect().item())
    tr = pl.scan_parquet(train).select("store_id", "product_id").unique().collect()
    ev = pl.scan_parquet(eval_).select("store_id", "product_id").unique().collect()
    out["series_train"] = tr.height
    out["series_eval"] = ev.height
    out["series_in_both"] = tr.join(ev, on=["store_id", "product_id"], how="inner").height
    w = pl.scan_parquet(train).group_by("city_id", "dt").agg(
        pl.col("precpt").n_unique().alias("n_precpt"), pl.col("avg_temperature").n_unique().alias("n_temp")
    )
    out["weather_max_distinct_precpt_per_city_day"] = int(w.select(pl.col("n_precpt").max()).collect().item())
    out["weather_max_distinct_temp_per_city_day"] = int(w.select(pl.col("n_temp").max()).collect().item())
    ws = pl.scan_parquet(train).group_by("store_id", "dt").agg(pl.col("precpt").n_unique().alias("n"))
    out["weather_max_distinct_precpt_per_store_day"] = int(ws.select(pl.col("n").max()).collect().item())
    return out


# --------------------------------------------------------------------------- chunked hourly profiling


def _zeros(n: int, dtype=np.int64) -> dict:
    return {"train_file": np.zeros(n, dtype), "eval": np.zeros(n, dtype)}


@dataclass
class Accumulator:
    status_values: Counter = field(default_factory=Counter)
    rows: Counter = field(default_factory=Counter)
    malformed_rows: Counter = field(default_factory=Counter)
    sale_invalid_elems: Counter = field(default_factory=Counter)
    valid_days: Counter = field(default_factory=Counter)
    observable_days: Counter = field(default_factory=Counter)  # source-defined (06:00-21:59)
    observable24_days: Counter = field(default_factory=Counter)  # diagnostic 24-hour rule
    so_window_hist: dict = field(default_factory=lambda: _zeros(WIN_LEN + 1))
    so24_hist: dict = field(default_factory=lambda: _zeros(HOURS + 1))
    hour_so: dict = field(default_factory=lambda: _zeros(HOURS))
    hour_valid: dict = field(default_factory=lambda: _zeros(HOURS))
    hour_sales_instock_trn: np.ndarray = field(default_factory=lambda: np.zeros(HOURS))
    hour_n_instock_trn: np.ndarray = field(default_factory=lambda: np.zeros(HOURS, np.int64))
    cnt_match: Counter = field(default_factory=Counter)
    cnt_rows_checked: int = 0
    cnt_mismatch_examples: list = field(default_factory=list)
    sales_in_so_hours: Counter = field(default_factory=Counter)
    so_hours_total: Counter = field(default_factory=Counter)
    zero_sale_instock: Counter = field(default_factory=Counter)
    instock_hours_total: Counter = field(default_factory=Counter)
    daily_sum_absdiff_gt_tol: Counter = field(default_factory=Counter)
    daily_sum_max_absdiff: float = 0.0
    # 24-hour episodes across consecutive days (diagnostic: crossing midnight)
    ep24_duration: Counter = field(default_factory=Counter)
    ep24_total: int = 0
    ep24_cross_midnight: int = 0
    ep24_boundary_censored: int = 0
    # window episodes (06:00-21:59) on TRAIN+VALIDATION days: timing, duration, per-day count
    epw_duration: Counter = field(default_factory=Counter)
    epw_start_hour: Counter = field(default_factory=Counter)
    epw_per_stockout_day: Counter = field(default_factory=Counter)
    epw_total: int = 0


def _to_matrix(df: pl.DataFrame, col: str) -> tuple[np.ndarray, np.ndarray]:
    """List column -> (N x 24) float matrix; null or wrong-length lists are flagged malformed."""
    lens = df[col].list.len().fill_null(-1).to_numpy()
    ok = lens == HOURS
    mat = np.full((df.height, HOURS), np.nan, dtype=np.float64)
    if ok.any():
        mat[ok] = df.filter(pl.Series(ok))[col].cast(pl.List(pl.Float64)).list.to_array(HOURS).to_numpy()
    return mat, ~ok


def runs(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Start indices and lengths of runs of True in a 1-D bool array."""
    d = np.diff(np.concatenate(([0], x.astype(np.int8), [0])))
    starts = np.flatnonzero(d == 1)
    return starts, np.flatnonzero(d == -1) - starts


def profile_chunk(df: pl.DataFrame, acc: Accumulator, date0: date, n_dates: int, tol: float) -> tuple[pl.DataFrame, pl.DataFrame]:
    df = df.sort("store_id", "product_id", "dt")
    S, mal_s = _to_matrix(df, "hours_sale")
    K, mal_k = _to_matrix(df, "hours_stock_status")
    malformed = mal_s | mal_k
    split = df["split"].to_numpy()
    day_idx = (df["dt"].str.to_date("%Y-%m-%d") - date0).dt.total_days().to_numpy()

    vals, cnts = np.unique(K[~malformed], return_counts=True)
    for v, c in zip(vals, cnts):
        acc.status_values["nan" if np.isnan(v) else (str(int(v)) if float(v).is_integer() else str(v))] += int(c)

    sale_bad = ~np.isfinite(S) | (S < 0)
    stat_bad = ~np.isin(K, (0.0, 1.0))
    day_valid = (~malformed) & (sale_bad.sum(1) == 0) & (stat_bad.sum(1) == 0)
    so = K == 1.0
    so24 = so.sum(1)
    sow = so[:, WIN].sum(1)
    observable = day_valid & (sow == 0)
    observable24 = day_valid & (so24 == 0)

    cnt = df["stock_hour6_22_cnt"].to_numpy()
    acc.cnt_rows_checked += int(day_valid.sum())
    for name, arr in (("idx6_21", sow), ("idx6_22", so[:, 6:23].sum(1)), ("idx0_23", so24)):
        acc.cnt_match[name] += int((day_valid & (arr == cnt)).sum())
    mism = day_valid & (sow != cnt)
    if mism.any() and len(acc.cnt_mismatch_examples) < 20:
        for i in np.flatnonzero(mism)[: 20 - len(acc.cnt_mismatch_examples)]:
            acc.cnt_mismatch_examples.append(
                {"store_id": int(df["store_id"][i]), "product_id": int(df["product_id"][i]), "dt": df["dt"][i],
                 "stock_hour6_22_cnt": int(cnt[i]), "sum_status_6_21": int(sow[i])}
            )

    daily_sum = np.where(malformed, np.nan, np.nansum(S, 1))
    absdiff = np.abs(daily_sum - df["sale_amount"].to_numpy())
    if np.isfinite(absdiff).any():
        acc.daily_sum_max_absdiff = float(max(acc.daily_sum_max_absdiff, np.nanmax(absdiff)))

    for sp in ("train_file", "eval"):
        m = split == sp
        acc.rows[sp] += int(m.sum())
        acc.malformed_rows[sp] += int((m & malformed).sum())
        acc.sale_invalid_elems[sp] += int(sale_bad[m & ~malformed].sum())
        mv = m & day_valid
        acc.valid_days[sp] += int(mv.sum())
        acc.observable_days[sp] += int((m & observable).sum())
        acc.observable24_days[sp] += int((m & observable24).sum())
        acc.so_window_hist[sp] += np.bincount(sow[mv], minlength=WIN_LEN + 1)[: WIN_LEN + 1]
        acc.so24_hist[sp] += np.bincount(so24[mv], minlength=HOURS + 1)[: HOURS + 1]
        acc.hour_so[sp] += so[mv].sum(0)
        acc.hour_valid[sp] += mv.sum()
        acc.sales_in_so_hours[sp] += int((so[mv] & (S[mv] > 0)).sum())
        acc.so_hours_total[sp] += int(so[mv].sum())
        instock = K[mv] == 0.0
        acc.instock_hours_total[sp] += int(instock.sum())
        with np.errstate(invalid="ignore"):
            acc.daily_sum_absdiff_gt_tol[sp] += int((m & (absdiff > tol)).sum())
        if sp == "train_file":
            mt = mv & (day_idx < TRAIN_DAYS)
            inst = K[mt] == 0.0
            acc.zero_sale_instock[sp] += int((inst & (S[mt] == 0)).sum())
            acc.hour_sales_instock_trn += np.where(inst, S[mt], 0).sum(0)
            acc.hour_n_instock_trn += inst.sum(0)

    # ---- per-series numpy statistics (episodes, persistence, DVS components)
    keys = (df["store_id"].to_numpy().astype(np.int64) << 32) | df["product_id"].to_numpy().astype(np.int64)
    bounds = np.flatnonzero(np.diff(keys)) + 1
    starts_rows = np.concatenate(([0], bounds))
    ends_rows = np.concatenate((bounds, [df.height]))
    ns = len(starts_rows)
    trn_eps = np.zeros(ns, np.int64)
    trn_ep_mean = np.full(ns, np.nan)
    trn_persist = np.full(ns, np.nan)
    trn_so_days = np.zeros(ns, np.int64)
    d90_instock = np.zeros(ns, np.int64)
    d90_valid = np.zeros(ns, np.int64)
    obs_masks, obs24_masks = [], []
    for j, (a, b) in enumerate(zip(starts_rows, ends_rows)):
        di = day_idx[a:b]
        vr = day_valid[a:b]
        seq = np.zeros((n_dates, HOURS), bool)
        vseq = np.zeros(n_dates, bool)
        seq[di[vr]] = so[a:b][vr]
        vseq[di[vr]] = True
        # 24-hour episodes across days (break at invalid/missing days)
        flat = seq.ravel()
        st, ln = runs(flat)
        if len(st):
            vflat = np.repeat(vseq, HOURS)
            end = st + ln - 1
            left_c = (st == 0) | ~np.concatenate(([False], vflat))[st]
            right_c = (end == flat.size - 1) | ~np.concatenate((vflat, [False]))[end + 1]
            acc.ep24_total += len(st)
            acc.ep24_cross_midnight += int(((st // HOURS) != (end // HOURS)).sum())
            acc.ep24_boundary_censored += int((left_c | right_c).sum())
            acc.ep24_duration.update(ln.tolist())
        # window episodes, per day (TRAIN+VALIDATION for the diagnostic library)
        win = seq[:, WIN]
        day_so = win.any(1) & vseq
        padded = np.concatenate((win[: LIB_LAST_DAY + 1], np.zeros((LIB_LAST_DAY + 1, 1), bool)), axis=1).ravel()
        s2, l2 = runs(padded)
        acc.epw_total += len(s2)
        acc.epw_duration.update(l2.tolist())
        acc.epw_start_hour.update(((s2 % (WIN_LEN + 1)) + WINDOW_START).tolist())
        per_day = win[: LIB_LAST_DAY + 1][day_so[: LIB_LAST_DAY + 1]]
        if len(per_day):
            n_starts = per_day[:, 0].astype(int) + (per_day[:, 1:] & ~per_day[:, :-1]).sum(1)
            acc.epw_per_stockout_day.update(n_starts.tolist())
        # TRAIN-window series stats
        trn = slice(0, TRAIN_DAYS)
        s3, l3 = runs(np.concatenate((win[trn], np.zeros((TRAIN_DAYS, 1), bool)), axis=1).ravel())
        trn_eps[j] = len(s3)
        trn_ep_mean[j] = float(l3.mean()) if len(l3) else np.nan
        tv = vseq[trn]
        tso = day_so[trn]
        trn_so_days[j] = int(tso.sum())
        prev, cur = tso[:-1], tso[1:]
        both_valid = tv[:-1] & tv[1:]
        denom = (prev & both_valid).sum()
        trn_persist[j] = float((prev & cur & both_valid).sum() / denom) if denom else np.nan
        # DVS components on days 0-89
        d90 = slice(0, 90)
        d90_valid[j] = int(vseq[d90].sum() * WIN_LEN)
        d90_instock[j] = int((~win[d90][vseq[d90]]).sum())
        m = np.full(n_dates, "-", dtype="<U1")
        m[di] = np.where(observable[a:b], "1", "0")
        obs_masks.append("".join(m.tolist()))
        m24 = np.full(n_dates, "-", dtype="<U1")
        m24[di] = np.where(observable24[a:b], "1", "0")
        obs24_masks.append("".join(m24.tolist()))

    day = df.select(list(ID_COLS) + ["dt", "split", "sale_amount", "discount", "activity_flag", "holiday_flag"]).with_columns(
        pl.Series("day_idx", day_idx),
        pl.Series("malformed", malformed),
        pl.Series("day_valid", day_valid),
        pl.Series("observable", observable),
        pl.Series("observable24", observable24),
        pl.Series("so24", so24),
        pl.Series("sow", sow),
    )
    trnf = (pl.col("day_idx") < TRAIN_DAYS) & pl.col("day_valid")
    evf = pl.col("split") == "eval"
    series = (
        day.group_by("store_id", "product_id", maintain_order=True)
        .agg(
            *[pl.col(c).first().alias(c) for c in ID_COLS if c not in ("store_id", "product_id")],
            *[pl.col(c).n_unique().alias(f"nuniq_{c}") for c in ("city_id", "first_category_id", "third_category_id")],
            (pl.col("split") == "train_file").sum().alias("n_train_file_days"),
            evf.sum().alias("n_eval_days"),
            pl.col("day_idx").n_unique().alias("n_dates"),
            pl.len().alias("n_rows"),
            pl.col("day_idx").min().alias("min_day_idx"),
            pl.col("day_idx").max().alias("max_day_idx"),
            pl.col("malformed").sum().alias("n_malformed_days"),
            (~pl.col("day_valid")).sum().alias("n_invalid_days"),
            # TRAIN-window statistics (days 0-55): the only inputs to tiers and cohort selection
            trnf.sum().alias("trn_valid_days"),
            pl.col("sale_amount").filter(trnf).sum().alias("trn_total_sales"),
            pl.col("sale_amount").filter(trnf).mean().alias("trn_mean_sales"),
            pl.col("sale_amount").filter(trnf).median().alias("trn_median_sales"),
            pl.col("sale_amount").filter(trnf).std().alias("trn_std_sales"),
            (pl.col("sale_amount").filter(trnf) == 0).mean().alias("trn_zero_sale_day_share"),
            pl.col("sale_amount").filter(trnf & pl.col("observable")).mean().alias("trn_mean_sales_observable"),
            (pl.col("sow").filter(trnf).sum() / (WIN_LEN * trnf.sum())).alias("trn_so_share_window"),
            (pl.col("so24").filter(trnf).sum() / (HOURS * trnf.sum())).alias("trn_so_share_24h"),
            (pl.col("sow").filter(trnf) > 0).mean().alias("trn_stockout_day_share"),
            pl.col("observable").filter(trnf).mean().alias("trn_observable_day_share"),
            pl.col("observable").filter(trnf).sum().alias("trn_observable_days"),
            pl.col("observable24").filter(trnf).mean().alias("trn_observable24_day_share"),
            pl.col("activity_flag").filter(trnf).mean().alias("trn_activity_share"),
            (pl.col("discount").filter(trnf) < 1).mean().alias("trn_discount_day_share"),
            # structural counts for later segments (no sales statistics)
            pl.col("observable").filter((pl.col("day_idx") >= 70) & (pl.col("day_idx") < 90)).sum().alias("itest_observable_days"),
            pl.col("observable").filter(evf).sum().alias("ev_observable_days"),
            pl.col("day_valid").filter(evf).sum().alias("ev_valid_days"),
        )
        .with_columns(
            pl.Series("trn_n_episodes", trn_eps),
            pl.Series("trn_mean_episode_hours", trn_ep_mean),
            pl.Series("trn_stockout_days", trn_so_days),
            pl.Series("trn_stockout_persistence", trn_persist),
            pl.Series("d90_valid_window_hours", d90_valid),
            pl.Series("d90_instock_window_hours", d90_instock),
            pl.Series("observable_mask", obs_masks),
            pl.Series("observable24_mask", obs24_masks),
        )
    )
    date_rows = day.select(
        "day_idx", "dt", "split", "day_valid", "observable", "observable24", "sow", "so24", "holiday_flag", "activity_flag",
        pl.when(pl.col("day_idx") < TRAIN_DAYS).then(pl.col("sale_amount")).otherwise(None).alias("sale_amount_trn"),
    )
    return series, date_rows


def run_profile(train: Path, eval_: Path, n_chunks: int = 20, tol: float = 1e-6, progress=print, guard=None) -> dict:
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
    acc = Accumulator()
    series_parts, date_parts = [], []
    cols = list(ID_COLS) + ["dt", "sale_amount", "hours_sale", "stock_hour6_22_cnt", "hours_stock_status",
                            "discount", "holiday_flag", "activity_flag"]
    for i, ch in enumerate(np.array_split(np.array(stores), n_chunks)):
        ids = ch.tolist()
        df = pl.concat([
            pl.scan_parquet(train).select(cols).filter(pl.col("store_id").is_in(ids)).with_columns(pl.lit("train_file").alias("split")),
            pl.scan_parquet(eval_).select(cols).filter(pl.col("store_id").is_in(ids)).with_columns(pl.lit("eval").alias("split")),
        ]).collect()
        s, d = profile_chunk(df, acc, date0, n_dates, tol)
        series_parts.append(s)
        date_parts.append(
            d.group_by("day_idx", "dt", "split").agg(
                pl.len().alias("rows"),
                pl.col("day_valid").sum().alias("valid_days"),
                pl.col("observable").sum().alias("observable_days"),
                pl.col("observable24").sum().alias("observable24_days"),
                pl.col("sow").sum().alias("so_window_hours"),
                pl.col("so24").sum().alias("so_hours_24h"),
                pl.col("holiday_flag").sum().alias("holiday_rows"),
                pl.col("activity_flag").sum().alias("activity_rows"),
                pl.col("sale_amount_trn").sum().alias("sales_sum_trn_only"),
            )
        )
        progress(f"chunk {i + 1}/{n_chunks}: {df.height} rows")
        del df
        if guard is not None:
            guard.check()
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
        "observable_days_window": dict(acc.observable_days),
        "observable_days_24h": dict(acc.observable24_days),
        "hours_stock_status_value_counts": dict(acc.status_values),
        "stockout_hours_in_window_per_day_hist": {k: arr(v) for k, v in acc.so_window_hist.items()},
        "stockout_hours_24h_per_day_hist": {k: arr(v) for k, v in acc.so24_hist.items()},
        "stockout_rate_by_hour": {k: arr(acc.hour_so[k] / np.maximum(acc.hour_valid[k], 1)) for k in acc.hour_so},
        "trn_mean_sales_by_hour_instock": arr(acc.hour_sales_instock_trn / np.maximum(acc.hour_n_instock_trn, 1)),
        "stock_hour6_22_cnt_consistency": {
            "valid_rows_checked": acc.cnt_rows_checked,
            "matches": dict(acc.cnt_match),
            "mismatch_examples_idx6_21": acc.cnt_mismatch_examples,
        },
        "sales_during_stockout_hours": {
            "hours_with_status1_and_sale_gt0": dict(acc.sales_in_so_hours),
            "status1_hours_total": dict(acc.so_hours_total),
        },
        "instock_hours": {"total": dict(acc.instock_hours_total), "trn_zero_sale": dict(acc.zero_sale_instock)},
        "sale_amount_vs_sum_hours_sale": {
            "rows_absdiff_gt_tol": dict(acc.daily_sum_absdiff_gt_tol),
            "max_absdiff": acc.daily_sum_max_absdiff,
        },
        "episodes_24h": {
            "total": acc.ep24_total,
            "cross_midnight": acc.ep24_cross_midnight,
            "boundary_censored": acc.ep24_boundary_censored,
            "duration_hours_hist": {str(k): v for k, v in sorted(acc.ep24_duration.items())},
        },
        "episodes_window_train_val": {
            "total": acc.epw_total,
            "duration_hours_hist": {str(k): v for k, v in sorted(acc.epw_duration.items())},
            "start_hour_hist": {str(k): v for k, v in sorted(acc.epw_start_hour.items())},
            "episodes_per_stockout_day_hist": {str(k): v for k, v in sorted(acc.epw_per_stockout_day.items())},
        },
    }
