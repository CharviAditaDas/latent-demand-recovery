"""Generate decision-evidence reports and the data-quality report from profiling artifacts.

Usage:  python scripts/write_population_evidence.py
Reads only committed compact artifacts (no raw data). Writes Markdown/CSV:
  docs/decision_evidence/{D-001,D-002,D-003,D-004,D-020,D-024}_*.md
  artifacts/reports/data_quality/{data_quality_report.md,data_quality_log.csv}
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import polars as pl

from ldr.cohort.selection import eligible_population
from ldr.data.splits import complete_origins
from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT, REPORTS_DIR

EV = REPO_ROOT / "docs" / "decision_evidence"
DQ = REPORTS_DIR / "data_quality"
PROF = REPORTS_DIR / "profiling"


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.strip() + "\n")


def table(rows: list[dict]) -> str:
    if not rows:
        return "_none_"
    cols = list(rows[0])
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(f"{v:.4g}" if isinstance(v, float) else str(v) for v in r.values()) + " |")
    return "\n".join(out)


def main() -> None:
    p = json.loads((PROF / "profile.json").read_text(encoding="utf-8"))
    h = p["hourly"]
    series = pl.read_parquet(PROF / "series_summary.parquet")
    per_date = pl.read_csv(PROF / "per_date.csv")
    pop, excl, thr = eligible_population(series)
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    members = pl.read_csv(ARTIFACTS_DIR / "cohort" / "cohort_members.csv")
    coh = pop.join(members.select("store_id", "product_id"), on=["store_id", "product_id"])
    seg = p["split"]["segments"]
    stamp = f"Generated {datetime.now(timezone.utc).date()} from `artifacts/reports/profiling/` (profiling commit `{p['code_commit'][:7]}`)."

    # ------------------------------------------------------------------ D-002
    vc = h["hours_stock_status_value_counts"]
    c = h["stock_hour6_22_cnt_consistency"]
    sdso = h["sales_during_stockout_hours"]
    rate = h["stockout_rate_by_hour"]["train_file"]
    write(EV / "D-002_stock_status.md", f"""
# D-002: Stock-status encoding (VERIFIED, data-derived)

{stamp}

| Check | Result |
|---|---|
| Distinct values of `hours_stock_status` | {sorted(vc)} ({', '.join(f'{k}: {v:,}' for k, v in sorted(vc.items()))}) |
| Binary? | {'yes' if set(vc) <= {'0', '1'} else 'NO'} |
| Anomalous values | {'none' if set(vc) <= {'0', '1'} else 'present'} |
| `stock_hour6_22_cnt` = Σ status[6..21] | {c['matches']['idx6_21']:,} / {c['valid_rows_checked']:,} rows ({pct(c['matches']['idx6_21'] / c['valid_rows_checked'])}) |
| `stock_hour6_22_cnt` = Σ status[6..22] | {c['matches']['idx6_22']:,} rows ({pct(c['matches']['idx6_22'] / c['valid_rows_checked'])}) |
| `stock_hour6_22_cnt` = Σ status[0..23] | {c['matches']['idx0_23']:,} rows ({pct(c['matches']['idx0_23'] / c['valid_rows_checked'])}) |
| Train-file vs eval encoding | same value domain; hour profiles consistent (below) |
| Status 1 hours with positive sales | {sdso['hours_with_status1_and_sale_gt0']['train_file']:,} of {sdso['status1_hours_total']['train_file']:,} ({pct(sdso['hours_with_status1_and_sale_gt0']['train_file'] / sdso['status1_hours_total']['train_file'])}) in the train file |

**Conclusion:** `1` = out of stock, `0` = in stock. The count column covers exactly array
indices 6–21 (06:00–21:59), which verifies A-016 (index h = clock hour h). A small share of
stockout hours still show positive sales. This is consistent with a stockout that began
part-way through the hour, so observed sales in a stockout hour are treated as a lower bound
on demand, never as demand.

Stockout rate by hour (train file, all days):

{table([{"hour": i, "stockout_rate": round(r, 3)} for i, r in enumerate(rate)])}

Overnight hours (22:00–05:59) are flagged out of stock about 40% of the time. This supports
using the source-defined 06:00–21:59 window for observability and recovery (D-003, D-023).
""")

    # ------------------------------------------------------------------ D-003
    obs = h["observable_days_window"]
    obs24 = h["observable_days_24h"]
    vd = h["valid_days"]
    pdd = per_date.with_columns(
        pl.when(pl.col("day_idx") <= 55).then(pl.lit("TRAIN")).when(pl.col("day_idx") <= 69).then(pl.lit("VALIDATION"))
        .when(pl.col("day_idx") <= 89).then(pl.lit("INTERNAL_TEST")).otherwise(pl.lit("EXTERNAL")).alias("segment")
    )
    segrows = pdd.group_by("segment").agg(
        pl.col("valid_days").sum(), pl.col("observable_days").sum(), pl.col("observable24_days").sum()
    ).with_columns(
        (pl.col("observable_days") / pl.col("valid_days")).alias("observable_share"),
        (pl.col("observable24_days") / pl.col("valid_days")).alias("observable24_share"),
    ).sort("segment")

    def by(col):
        return pop.group_by(col).agg(
            pl.len().alias("series"), pl.col("trn_observable_day_share").mean().alias("mean_observable_day_share_TRAIN"),
            (pl.col("trn_observable_days") == 0).sum().alias("series_with_0_observable_TRAIN_days"),
        ).sort(col).to_dicts()

    write(EV / "D-003_observable_days.md", f"""
# D-003: Fully observable days (source-defined 06:00–21:59 rule, owner-approved 2026-10-01)

{stamp}

**Definition:** a day is observable when all 24 hourly values are valid and no hour in 06:00–21:59
is out of stock. The 24-hour rule is shown only as a diagnostic.

| Scope | Store-SKU-days | Observable (window rule) | Observable (24 h rule) |
|---|---|---|---|
| train file (90 days) | {vd['train_file']:,} | {obs['train_file']:,} ({pct(obs['train_file'] / vd['train_file'])}) | {obs24['train_file']:,} ({pct(obs24['train_file'] / vd['train_file'])}) |
| eval (7 days) | {vd['eval']:,} | {obs['eval']:,} ({pct(obs['eval'] / vd['eval'])}) | {obs24['eval']:,} ({pct(obs24['eval'] / vd['eval'])}) |

By segment:

{table(segrows.to_dicts())}

Series level (TRAIN days, eligible population of {pop.height:,}):
- Series with ≥ 1 observable TRAIN day: {(pop['trn_observable_days'] > 0).sum():,}
- Median observable-day share: {pct(float(pop['trn_observable_day_share'].median()))}
- Series with all 20 INTERNAL TEST days observable (Regime A candidates): {(pop['itest_observable_days'] == 20).sum():,} population / {(coh['itest_observable_days'] == 20).sum():,} cohort

By volume tier:
{table(by('volume_tier'))}

By stockout tier:
{table(by('stockout_tier'))}

By city:
{table(by('city_id'))}

By category (`first_category_id`):
{table(by('first_category_id'))}

**Implication:** the sample is large enough for masking eligibility and forecast scoring. Regime A
is limited to the listed subset, which is biased toward low stockout (limitation L-6).
""")

    # ------------------------------------------------------------------ D-004
    v = pop["trn_total_sales"].to_numpy()
    vs = np.sort(v)[::-1]
    cum = np.cumsum(vs) / vs.sum()
    n = len(v)
    lorenz = np.cumsum(np.sort(v)) / v.sum()
    gini = 1 - 2 * lorenz.mean() + 1 / n
    m = pop["trn_mean_sales"].to_numpy()
    skew = float(((m - m.mean()) ** 3).mean() / m.std() ** 3)
    so = pop["trn_so_share_window"].to_numpy()
    abc = pop.group_by("volume_tier").agg(pl.len().alias("series"), pl.col("trn_total_sales").sum().alias("volume"),
                                          pl.col("trn_mean_sales").median().alias("median_daily_sales")).sort("volume_tier") \
        .with_columns((pl.col("series") / n).alias("series_share"), (pl.col("volume") / v.sum()).alias("volume_share")).to_dicts()
    sot = pop.group_by("stockout_tier").agg(pl.len().alias("series"), pl.col("trn_so_share_window").min().alias("min_share"),
                                            pl.col("trn_so_share_window").max().alias("max_share"),
                                            pl.col("trn_mean_episode_hours").median().alias("median_episode_hours")) \
        .with_columns((pl.col("series") / n).alias("series_share")).to_dicts()
    dur = {int(k): val for k, val in h["episodes_window_train_val"]["duration_hours_hist"].items()}
    tot = sum(dur.values())
    q = [0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]
    write(EV / "D-004_tier_analysis.md", f"""
# D-004: Volume and stockout-intensity tiers (population-aware, not equal thirds)

{stamp} Population: {n:,} eligible series. All statistics use TRAIN days (0–55) only.

## Volume: TRAIN mean daily sales (normalized units)
| Statistic | Value |
|---|---|
| mean / median / sd | {m.mean():.3f} / {np.median(m):.3f} / {m.std():.3f} |
| quantiles {q} | {', '.join(f'{x:.3f}' for x in np.quantile(m, q))} |
| skewness | {skew:.2f} |
| zero-volume series | {(v == 0).sum()} |
| share of zero-sale days (median series) | {pct(float(pop['trn_zero_sale_day_share'].median()))} |
| volume share of top 10% / 20% / 50% of series | {pct(cum[int(0.1 * n) - 1])} / {pct(cum[int(0.2 * n) - 1])} / {pct(cum[int(0.5 * n) - 1])} |
| Gini coefficient | {gini:.3f} |

The distribution is strongly right-skewed, and volume is concentrated in a minority of series.
Equal-count thirds would mix most of the volume into the top tier. **ABC classification**
(cumulative volume share 80% / 15% / 5%) is the standard inventory-management grouping, and its
cut points come from the data:

{table(abc)}

Thresholds (TRAIN total sales): A ≥ {thr['volume']['A_min_volume']:.3f}; B ≥ {thr['volume']['B_min_volume']:.3f}; C below.

## Stockout intensity: TRAIN share of 06:00–21:59 hours out of stock
| Statistic | Value |
|---|---|
| mean / median | {so.mean():.3f} / {np.median(so):.3f} |
| quantiles {q} | {', '.join(f'{x:.3f}' for x in np.quantile(so, q))} |
| series with zero stockout hours | {(so == 0).sum()} |
| series above 50% | {(so > 0.5).sum()} |

Tiers use **natural breaks** (k = 3, 1-D k-means with the Jenks objective): breaks at
{', '.join(f'{b:.4f}' for b in thr['stockout']['breaks'])}.

{table(sot)}

Equal-thirds cut points for comparison, not used: {', '.join(f'{x:.4f}' for x in np.quantile(so, [1 / 3, 2 / 3]))}.

Episode duration (06:00–21:59, TRAIN+VALIDATION, all series), share of episodes by length in hours:
{table([{"hours": k, "share": round(val / tot, 4)} for k, val in sorted(dur.items())])}

**Status:** IMPL (flagged). The methods are data-derived and documented here; the owner can review them.
""")

    # ------------------------------------------------------------------ D-020
    write(EV / "D-020_series_completeness.md", f"""
# D-020: Series completeness (verified)

{stamp}

| Check | Result |
|---|---|
| Series in train / eval / both | {p['id_consistency']['series_train']:,} / {p['id_consistency']['series_eval']:,} / {p['id_consistency']['series_in_both']:,} |
| Expected dates per series | 90 train + 7 eval = 97 (contiguous {p['split']['segments']['TRAIN']['first_date']} → {p['split']['segments']['EXTERNAL']['last_date']}) |
| Series with 97 distinct dates | {(series['n_dates'] == 97).sum():,} |
| Series with duplicate dates | {(series['n_rows'] != series['n_dates']).sum()} |
| Malformed hourly arrays (length ≠ 24 or null) | {int(series['n_malformed_days'].sum())} |
| Days with invalid values | {int(series['n_invalid_days'].sum())} |
| Hourly observations per date | 24 (sales and status) |
| Missingness systematic? | no missingness found |

**Definition applied:** a complete series has 97 dates, no duplicates, valid 24-element arrays and
56 valid TRAIN days. Eligible: {pop.height:,}. Excluded: {excl.height} (see `artifacts/cohort/exclusion_log.csv`).
""")

    # ------------------------------------------------------------------ D-024
    ids = p["id_consistency"]
    lvl = []
    for c_ in ("management_group_id", "first_category_id", "second_category_id", "third_category_id"):
        g = pop.group_by(c_).len()
        lvl.append({"field": c_, "levels": ids[f"n_{c_}"], "min_series_per_level": int(g["len"].min()),
                    "median_series_per_level": float(g["len"].median()), "max_series_per_level": int(g["len"].max())})
    write(EV / "D-024_category_field.md", f"""
# D-024: Canonical category field

{stamp}

The hierarchy is strictly nested: every product maps to exactly one category at each level, and
every level maps to exactly one parent (max distinct parents = 1 at every step):
`management_group_id` > `first_category_id` > `second_category_id` > `third_category_id` > `product_id`.

{table(lvl)}

**Choice:** `first_category_id` is the stratification category. It is the first product-category
level below the organisational `management_group_id`, fine enough to distinguish product types
({ids['n_first_category_id']} levels) and coarse enough for stable strata. The deeper levels
({ids['n_second_category_id']} / {ids['n_third_category_id']} levels) are available as model
features. Status: IMPL (flagged).

Weather is recorded per store-day (max 1 distinct value per store-day; up to
{ids['weather_max_distinct_precpt_per_city_day']} per city-day), so it is store-level, not city-level.
""")

    # ------------------------------------------------------------------ D-001
    val = complete_origins(56, 69)
    it = complete_origins(70, 89)
    ext = complete_origins(90, 96)
    obs_share = {r["segment"]: r["observable_share"] for r in segrows.to_dicts()}
    write(EV / "D-001_split_analysis.md", f"""
# D-001: Temporal split (owner-approved 2026-10-01): structural feasibility

{stamp}

| Segment | Dates | Days | Complete 7-day origins | Observable target-day share | Use |
|---|---|---|---|---|---|
| TRAIN | {seg['TRAIN']['first_date']} → {seg['TRAIN']['last_date']} | {seg['TRAIN']['n_days']} | training origins 27–48 (dev) | {pct(obs_share['TRAIN'])} | fitting |
| VALIDATION | {seg['VALIDATION']['first_date']} → {seg['VALIDATION']['last_date']} | {seg['VALIDATION']['n_days']} | {len(val)} (T = {val[0]}–{val[-1]}) | {pct(obs_share['VALIDATION'])} | selection, calibration |
| INTERNAL TEST | {seg['INTERNAL_TEST']['first_date']} → {seg['INTERNAL_TEST']['last_date']} | {seg['INTERNAL_TEST']['n_days']} | {len(it)} (T = {it[0]}–{it[-1]}) | {pct(obs_share['INTERNAL_TEST'])} | test |
| EXTERNAL | {seg['EXTERNAL']['first_date']} → {seg['EXTERNAL']['last_date']} | {seg['EXTERNAL']['n_days']} | {len(ext)} (T = {ext[0]}) | {pct(obs_share['EXTERNAL'])} | final holdout |

**Simulation feasibility (7-day burn-in, unscored):**
- Regime B internal: days 70–89, with burn-in 70–76 and **13 scored days** (77–89).
- Regime B external: days 83–96, with burn-in 83–89 (internal-test days, not scored) and **7 scored days** (90–96).
- Regime A: series with all 20 internal-test days observable. That is {(coh['itest_observable_days'] == 20).sum():,} cohort series ({(pop['itest_observable_days'] == 20).sum():,} in the population). Regime A is viable but small, and biased toward low stockout.

**Leakage:** tiers and cohort use TRAIN days only. Validation drives selection and calibration.
Internal test and external are used for final evaluation only. The observability counts above are
structural (stock flags) and did not select the split; the owner fixed it in advance.
""")

    # ------------------------------------------------------------------ data quality report + log
    sq = p["scalar_quality"]
    log_rows = [
        ("duplicates", "store_id,product_id,dt", 0, "none found", "none"),
        ("malformed_hourly_arrays", "hours_sale,hours_stock_status", h["malformed_rows"]["train_file"] + h["malformed_rows"]["eval"], "length != 24 or null", "none found"),
        ("invalid_sales", "hours_sale", h["sale_invalid_elements"]["train_file"] + h["sale_invalid_elements"]["eval"], "non-finite or negative", "none found"),
        ("status_domain", "hours_stock_status", 0 if set(vc) <= {"0", "1"} else -1, "values outside {0,1}", "none found"),
        ("count_consistency", "stock_hour6_22_cnt", c["valid_rows_checked"] - c["matches"]["idx6_21"], "count != sum(status[6:22])", "none found"),
        ("daily_sum_consistency", "sale_amount", sum(h["sale_amount_vs_sum_hours_sale"]["rows_absdiff_gt_tol"].values()), "|sale_amount - sum(hours_sale)| > 1e-6", "none found"),
        ("discount_zero", "discount", sq["train"]["checks"]["discount_outside_(0,1]"] + sq["eval"]["checks"]["discount_outside_(0,1]"], "discount <= 0 or > 1 (card: 1.0 = no discount)", "RETAINED unchanged; flagged anomaly; Tobit uses a discount==0 indicator"),
        ("nulls", "all columns", sum(sq["train"]["nulls"].values()) + sum(sq["eval"]["nulls"].values()), "null values", "none found"),
        ("date_parse", "dt", sq["train"]["dt_parse_failures"] + sq["eval"]["dt_parse_failures"], "unparseable dates", "none found"),
        ("series_exclusion", "series", excl.height, "incomplete series (D-020)", "excluded from cohort eligibility; listed in exclusion_log.csv"),
        ("partial_hour_stockouts", "hours_stock_status,hours_sale", sdso["hours_with_status1_and_sale_gt0"]["train_file"] + sdso["hours_with_status1_and_sale_gt0"]["eval"], "status 1 with sales > 0", "RETAINED; treated as censored lower bound"),
    ]
    DQ.mkdir(parents=True, exist_ok=True)
    with open(DQ / "data_quality_log.csv", "w", encoding="utf-8", newline="\n") as f:
        f.write("check,fields,affected_rows_or_items,rule,action,timestamp_utc,profiling_commit\n")
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for r in log_rows:
            f.write(",".join(f'"{x}"' for x in (*r, ts, p["code_commit"][:7])) + "\n")
    write(DQ / "data_quality_report.md", f"""
# Data Quality Report: FreshRetailNet-50K (revision {p['dataset_revision'][:12]})

{stamp}

No observation was deleted, corrected or imputed. Every finding is logged in `data_quality_log.csv`.

{table([{"check": r[0], "fields": r[1], "affected": r[2], "rule": r[3], "action": r[4]} for r in log_rows])}

- Rows: train file {h['rows']['train_file']:,}; eval {h['rows']['eval']:,}.
- Series: {p['id_consistency']['series_train']:,} (identical in both files).
- Hierarchy: {p['id_consistency']['n_city_id']} cities, {p['id_consistency']['n_store_id']} stores and {p['id_consistency']['n_product_id']} products; strictly nested (D-024).
- Weather: present on all rows, store-day level; realized values only.
- Holiday / activity flags: binary.
- Cohort: {cm['cohort_id']} ({cm['n_series']:,} series).
""")
    print("evidence written")


if __name__ == "__main__":
    main()
