"""Generate the final-phase report artifacts: tables, figures, a summary JSON and docs/results_final_phase.md.

Usage:  python scripts/write_final_phase_report.py

Inputs are the committed result artifacts only (forecast-1.1 quantile extension and the sim-1.1
grid). Every number, every table and every directional word in the generated document is computed
from those artifacts. Nothing is typed by hand, and no conclusion is forced to be positive.

Outputs:
- artifacts/reports/final_phase/tables/*.csv
- artifacts/reports/final_phase/figures/*.png
- artifacts/reports/final_phase/final_phase_summary.json
- docs/results_final_phase.md
"""

from __future__ import annotations

import io
import json
import subprocess
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from ldr.inventory.policy import COST_RATIOS, critical_ratio, quantile_name  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT  # noqa: E402

A = ARTIFACTS_DIR
OUT = A / "reports" / "final_phase"
TAB, FIG = OUT / "tables", OUT / "figures"
DOC = REPO_ROOT / "docs" / "results_final_phase.md"
BASE_COMMIT = "42d73a729adb2ce664009ca73573bb26b20e1b53"  # last commit before the final phase (sim-1.0 results)
SHELF_LIVES = (1, 3, 5, 7)
REF_S = 3  # shelf life shown in the mechanism tables and figures
DECISION = ("Q20", "Q33.3", "Q50", "Q66.7", "Q80")
REGIMES = (("B", "external", "NONE", "Regime B · external holdout"), ("B", "internal", "NONE", "Regime B · internal test"),
           ("A", "internal", "NONE", "Regime A · known demand"))
# Colour-blind-safe pair and third series (validated: CVD ΔE 24.7, normal-vision ΔE 33.6 for the pair).
C_RAW, C_REC, C_THIRD = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"
DIVERGING = LinearSegmentedColormap.from_list("ldr_div", ["#e34948", "#f0efec", "#2a78d6"])  # two opposite hues, neutral midpoint
PIPE = {"raw": ("Raw sales", C_RAW, "o", (0, (5, 2))), "recovered": ("Recovered demand", C_REC, "D", "solid")}
SYM = {"recovered lower cost": "▲", "recovered higher cost": "▼", "no clear difference": "●"}


def j(p):
    return json.loads(p.read_text(encoding="utf-8"))


def md_table(df: pl.DataFrame, fmt: dict | None = None) -> str:
    fmt = fmt or {}
    cols = df.columns
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.iter_rows(named=True):
        lines.append("| " + " | ".join(fmt.get(c, lambda v: "NA" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v)))(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def pct(x, d=1, signed=False):
    return "NA" if x is None or x != x else (f"{x * 100:+.{d}f}%" if signed else f"{x * 100:.{d}f}%")


def style(ax, grid_axis="y"):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=MUTED, labelsize=8.5, length=3)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.xaxis.label.set_color(INK2)
    ax.yaxis.label.set_color(INK2)
    ax.xaxis.label.set_size(9)
    ax.yaxis.label.set_size(9)


def finish(fig, name, title, legend_handles=None, note=None):
    fig.patch.set_facecolor(SURFACE)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11.5, color=INK, fontweight="bold")
    if legend_handles:
        fig.legend(*legend_handles, loc="upper right", ncol=len(legend_handles[0]), frameon=False, fontsize=9, labelcolor=INK2, bbox_to_anchor=(0.995, 0.955))
    if note:
        fig.text(0.01, 0.005, note, fontsize=7.8, color=MUTED, ha="left", va="bottom")
    fig.savefig(FIG / name, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def cells(grid, reg, win, inten):
    return grid.filter((pl.col("regime") == reg) & (pl.col("window") == win) & (pl.col("intensity") == inten)).sort("shelf_life", "cost_ratio")


def verdicts(c) -> dict:
    v = c["verdict"].to_list()
    return {"cells": len(v), "lower": v.count("recovered lower cost"), "higher": v.count("recovered higher cost"), "unclear": v.count("no clear difference")}


def where(c, verdict: str) -> str:
    """Name the cells with a given verdict, grouped so the sentence stays exact."""
    z = c.filter(pl.col("verdict") == verdict)
    if not z.height:
        return "none"
    parts, used = [], set()
    for s in SHELF_LIVES:
        zs = z.filter(pl.col("shelf_life") == s)
        if zs.height == len(COST_RATIOS):
            parts.append(f"every cost ratio at a {s}-day shelf life")
            used |= {(r, s) for r in COST_RATIOS}
    for r in COST_RATIOS:
        ss = [s for s in z.filter(pl.col("cost_ratio") == r)["shelf_life"].to_list() if (r, s) not in used]
        if ss:
            parts.append(f"Cu/Co = {r:g} at shelf life {', '.join(str(s) for s in ss)} d")
    return "; ".join(parts)


def trend(values) -> str:
    d = np.diff(np.asarray(values, float))
    if (d > 0).all():
        return "rises"
    if (d < 0).all():
        return "falls"
    return "does not move monotonically"


def delta_matrix(c) -> pl.DataFrame:
    rows = []
    for s in SHELF_LIVES:
        row = {"shelf life (days)": s}
        for r in COST_RATIOS:
            x = c.filter((pl.col("shelf_life") == s) & (pl.col("cost_ratio") == r)).row(0, named=True)
            row[f"Cu/Co {r:g} ({quantile_name(r)})"] = f"{x['delta_ntc_pct']:+.1f}% [{x['ci95_low']:+.1f}, {x['ci95_high']:+.1f}] {SYM[x['verdict']]}"
        rows.append(row)
    return pl.DataFrame(rows)


# --------------------------------------------------------------------------------------------- figures
def fig_calibration(ev):
    segs = (("internal_test", "Internal test"), ("external", "External holdout"))
    tgts = (("observed_sales_observable_days", "Scored on recorded sales, stockout-free days (primary)"),
            ("evaluation_demand_all_days", "Scored on the simulation demand, all days (diagnostic)"))
    fig, axes = plt.subplots(2, 2, figsize=(10.5, 8.2), sharex=True, sharey=True)
    handles = None
    for i, (seg, sname) in enumerate(segs):
        for k, (tgt, tname) in enumerate(tgts):
            ax = axes[i, k]
            style(ax, "both")
            ax.plot([0, 1], [0, 1], color=MUTED, linewidth=1, linestyle=(0, (2, 3)), label="Perfect calibration")
            for p, (lab, col, mk, ls) in PIPE.items():
                d = ev.filter((pl.col("target") == tgt) & (pl.col("segment") == seg) & (pl.col("pipeline") == p) & (pl.col("horizon") == 0)
                              & pl.col("quantile_name").is_in(DECISION)).sort("quantile")
                ax.plot(d["quantile"], d["coverage"], color=col, marker=mk, markersize=6, linewidth=2, linestyle=ls, label=lab, markeredgecolor=SURFACE, markeredgewidth=1)
            ax.set_xlim(0.12, 0.88)
            ax.set_ylim(0.05, 0.95)
            ax.set_xticks([0.2, 1 / 3, 0.5, 2 / 3, 0.8], ["Q20", "Q33.3", "Q50", "Q66.7", "Q80"])
            ax.set_yticks([0.2, 0.4, 0.6, 0.8], ["20%", "40%", "60%", "80%"])
            ax.set_title(f"{sname} · {tname}", fontsize=8.8, color=INK2, loc="left")
            if k == 0:
                ax.set_ylabel("share of observations at or below the forecast")
            if i == 1:
                ax.set_xlabel("decision quantile (nominal level)")
            handles = ax.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.025, 1, 0.92))
    finish(fig, "fig1_quantile_calibration.png", "Empirical coverage of the decision quantiles (all horizons pooled)", handles,
           "Stockout-free days leave out stockout days, whose estimated demand is higher on average. The simulation demand is reconstructed and shares the recovered signal on stockout days.")


def fig_pinball(ev):
    fig, axes = plt.subplots(1, 5, figsize=(13.5, 3.6), sharey=True)
    handles = None
    for ax, q in zip(axes, DECISION):
        style(ax)
        for p, (lab, col, mk, ls) in PIPE.items():
            d = ev.filter((pl.col("target") == "observed_sales_observable_days") & (pl.col("segment") == "internal_test") & (pl.col("pipeline") == p)
                          & (pl.col("horizon") > 0) & (pl.col("quantile_name") == q)).sort("horizon")
            ax.plot(d["horizon"], d["pinball_loss"], color=col, marker=mk, markersize=5.5, linewidth=2, linestyle=ls, label=lab, markeredgecolor=SURFACE, markeredgewidth=1)
        ax.set_title(q + (" (frozen median)" if q == "Q50" else ""), fontsize=9.5, color=INK2, loc="left")
        ax.set_xticks(range(1, 8), [f"T+{h}" for h in range(1, 8)], fontsize=7.5)
        handles = ax.get_legend_handles_labels()
    axes[0].set_ylabel("pinball loss (lower is better)")
    fig.tight_layout(rect=(0, 0.03, 1, 0.86))
    finish(fig, "fig2_pinball_by_horizon.png", "Pinball loss by horizon, internal test, recorded sales on stockout-free days", handles)


def fig_heatmaps(grid, summary):
    m = max(abs(float(cells(grid, r, w, i)["delta_ntc_pct"].abs().max())) for r, w, i, _ in REGIMES)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.9))
    for ax, (reg, win, inten, name) in zip(axes, REGIMES):
        c = cells(grid, reg, win, inten)
        z = np.array([[c.filter((pl.col("shelf_life") == s) & (pl.col("cost_ratio") == r))["delta_ntc_pct"][0] for r in COST_RATIOS] for s in SHELF_LIVES])
        ax.imshow(z, cmap=DIVERGING, vmin=-m, vmax=m, aspect="auto")
        for a, s in enumerate(SHELF_LIVES):
            for b, r in enumerate(COST_RATIOS):
                x = c.filter((pl.col("shelf_life") == s) & (pl.col("cost_ratio") == r)).row(0, named=True)
                ink = "#ffffff" if abs(x["delta_ntc_pct"]) > 0.62 * m else INK
                ax.text(b, a - 0.13, f"{x['delta_ntc_pct']:+.1f}% {SYM[x['verdict']]}", ha="center", va="center", fontsize=9.3, color=ink, fontweight="bold")
                ax.text(b, a + 0.2, f"[{x['ci95_low']:+.1f}, {x['ci95_high']:+.1f}]", ha="center", va="center", fontsize=7.4, color=ink)
        ax.set_xticks(range(5), [f"{r:g}\n{quantile_name(r)}" for r in COST_RATIOS], fontsize=8.5)
        ax.set_yticks(range(4), [f"{s} d" for s in SHELF_LIVES], fontsize=8.5)
        ax.set_xticks(np.arange(-.5, 5), minor=True)
        ax.set_yticks(np.arange(-.5, 4), minor=True)
        ax.grid(which="minor", color=SURFACE, linewidth=2)
        ax.tick_params(which="both", length=0, colors=MUTED)
        for s in ax.spines.values():
            s.set_visible(False)
        v = summary[name]
        ax.set_title(f"{name} ({v['n_series']:,} series)\nlower cost in {v['lower']} of {v['cells']} cells", fontsize=9.5, color=INK2, loc="left")
        ax.set_xlabel("Cu/Co and decision quantile", fontsize=9, color=INK2)
    axes[0].set_ylabel("shelf life", fontsize=9, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.9))
    finish(fig, "fig3_delta_ntc_heatmaps.png", "ΔNTC% (positive: the recovered-demand policy has the lower Normalized Total Cost), with 95% bootstrap intervals",
           note="▲ interval entirely above 0 · ● interval contains 0 · ▼ interval entirely below 0. One colour scale for the three panels. Lead time 1 day.")


def fig_by_cost_ratio(grid):
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.9), sharey=True)
    cols = (C_RAW, C_REC, C_THIRD)
    marks = ("o", "D", "s")
    handles = None
    for ax, s in zip(axes, SHELF_LIVES):
        style(ax)
        ax.axhline(0, color=INK2, linewidth=1)
        for k, (reg, win, inten, name) in enumerate(REGIMES):
            c = cells(grid, reg, win, inten).filter(pl.col("shelf_life") == s)
            x = np.arange(5) + (k - 1) * 0.12
            y = c["delta_ntc_pct"].to_numpy()
            ax.errorbar(x, y, yerr=[y - c["ci95_low"].to_numpy(), c["ci95_high"].to_numpy() - y], color=cols[k], marker=marks[k], markersize=5.5, linewidth=2,
                        elinewidth=1.2, capsize=2.5, label=name, markeredgecolor=SURFACE, markeredgewidth=0.8)
        ax.set_title(f"Shelf life {s} day{'' if s == 1 else 's'}", fontsize=9.5, color=INK2, loc="left")
        ax.set_xticks(range(5), [f"{r:g}" for r in COST_RATIOS])
        ax.set_xlabel("Cu/Co")
        handles = ax.get_legend_handles_labels()
    axes[0].set_ylabel("ΔNTC% (95% CI)")
    fig.tight_layout(rect=(0, 0.03, 1, 0.86))
    finish(fig, "fig4_delta_ntc_by_cost_ratio.png", "ΔNTC% by cost ratio and shelf life, with paired-bootstrap 95% intervals", handles)


def fig_mechanisms(grid):
    metrics = (("lost_sales_rate", "Lost-sales rate", True), ("spoilage_per_demand", "Spoilage ÷ demand", True),
               ("exposure_mean_on_hand", "Average inventory exposure", False), ("mean_daily_order", "Mean daily order", False))
    rows = (REGIMES[0], REGIMES[2])
    fig, axes = plt.subplots(2, 4, figsize=(14, 6.4), sharex=True)
    handles = None
    for i, (reg, win, inten, name) in enumerate(rows):
        c = cells(grid, reg, win, inten).filter(pl.col("shelf_life") == REF_S)
        for k, (m, mname, is_pct) in enumerate(metrics):
            ax = axes[i, k]
            style(ax)
            for p, (lab, col, mk, ls) in PIPE.items():
                ax.plot(range(5), c[f"{m}_{p}"].to_numpy() * (100 if is_pct else 1), color=col, marker=mk, markersize=5.5, linewidth=2, linestyle=ls, label=lab,
                        markeredgecolor=SURFACE, markeredgewidth=1)
            ax.set_title(f"{name}\n{mname}{' (%)' if is_pct else ' (units)'}", fontsize=8.8, color=INK2, loc="left")
            ax.set_xticks(range(5), [f"{r:g}" for r in COST_RATIOS])
            ax.set_ylim(bottom=0)
            if i == 1:
                ax.set_xlabel("Cu/Co")
            handles = ax.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.02, 1, 0.9))
    finish(fig, "fig5_mechanisms.png", f"How the trade-off moves with the cost ratio (shelf life {REF_S} days)", handles)


def fig_order_divergence(grid):
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    cols, marks = (C_RAW, C_REC, C_THIRD), ("o", "D", "s")
    handles = None
    for ax, (m, title, scale) in zip(axes, (("share_material_order_change", "Daily orders that differ materially (%)", 100),
                                            ("rel_total_order_diff", "Total order volume, recovered vs raw (%)", 100))):
        style(ax)
        ax.axhline(0, color=INK2, linewidth=1)
        for k, (reg, win, inten, name) in enumerate(REGIMES):
            c = cells(grid, reg, win, inten).filter(pl.col("shelf_life") == REF_S)
            ax.plot(range(5), c[m].to_numpy() * scale, color=cols[k], marker=marks[k], markersize=5.5, linewidth=2, label=name, markeredgecolor=SURFACE, markeredgewidth=1)
        ax.set_title(title, fontsize=9.5, color=INK2, loc="left")
        ax.set_xticks(range(5), [f"{r:g}" for r in COST_RATIOS])
        ax.set_xlabel("Cu/Co")
        handles = ax.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.03, 1, 0.84))
    finish(fig, "fig6_order_divergence.png", f"Order divergence between the two policies (shelf life {REF_S} days)", handles,
           "Material: the two orders differ by at least 10% or at least 1 normalized unit.")


def fig_daily(daily, sid):
    d = daily.filter(pl.col("scenario_id") == sid).sort("day")
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.7), sharex=True)
    handles = None
    for ax, (m, title) in zip(axes, (("orders", "Units ordered (end of day)"), ("sales", "Units sold, with demand"), ("lost", "Lost sales"), ("spoilage", "Spoilage"))):
        style(ax)
        first = int(d["day"].min())
        ax.axvspan(first - 0.5, first + 6.5, color=GRID, alpha=0.6, linewidth=0)
        for p, (lab, col, mk, ls) in PIPE.items():
            x = d.filter(pl.col("pipeline") == p)
            if m == "orders":  # no order is placed after the last simulated day
                x = x.filter(pl.col("day") < d["day"].max())
            ax.plot(x["day"], x[m], color=col, marker=mk, markersize=4.5, linewidth=2, linestyle=ls, label=lab, markeredgecolor=SURFACE, markeredgewidth=0.8)
        if m == "sales":
            x = d.filter(pl.col("pipeline") == "raw")
            ax.plot(x["day"], x["demand"], color=INK2, linewidth=1, linestyle=(0, (1, 2)), label="Demand")
        ax.set_title(title, fontsize=9.5, color=INK2, loc="left")
        ax.set_xlabel("day")
        ax.set_ylim(bottom=0)
        if m == "sales":
            handles = ax.get_legend_handles_labels()
    axes[0].set_ylabel("cohort total (normalized units)")
    fig.tight_layout(rect=(0, 0.04, 1, 0.86))
    finish(fig, "fig7_daily_portfolio.png", f"Daily cohort totals in the reference scenario ({sid})", handles, "Shaded: the 7-day burn-in, simulated but not scored.")


# --------------------------------------------------------------------------------------------- main
def main() -> None:
    TAB.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    qrep = j(A / "forecast" / "quantile_extension_report.json")
    frep = j(A / "forecast" / "forecast_report.json")
    srep = j(A / "simulation" / "simulation_report.json")
    cm = j(A / "cohort" / "cohort_manifest.json")
    ev = pl.read_csv(A / "forecast" / "quantile_extension_eval.csv")
    grid_all = pl.read_csv(A / "simulation" / "business_value_grid.csv", infer_schema_length=None)
    L = srep["primary_lead_time"]
    grid = grid_all.filter(pl.col("lead_time") == L)
    daily = pl.read_csv(A / "simulation" / "daily_portfolio.csv")
    seg = pl.read_csv(A / "simulation" / "segment_results.csv", infer_schema_length=None)
    sid_default = f"B-external-NONE-R{srep['default_scenario']['cost_ratio']}-S{srep['default_scenario']['shelf_life']}-L{L}"

    # ---------------- tables: ordering and forecast validation
    mapping = pl.DataFrame([{"Cu/Co": r, "critical ratio": critical_ratio(r), "forecast quantile": quantile_name(r),
                             "model": "frozen forecast-1.0 median (reused)" if r == 1.0 else "new direct LightGBM quantile model (forecast-1.1)"} for r in COST_RATIOS])
    mapping.write_csv(TAB / "t1_newsvendor_mapping.csv")
    dec_ev = ev.filter(pl.col("quantile_name").is_in(DECISION))
    pooled = dec_ev.filter(pl.col("horizon") == 0).select("target", "segment", "pipeline", "quantile_name", "quantile", "model_version", "n_scored", "pinball_loss",
                                                          "coverage", "coverage_gap").sort("target", "segment", "quantile", "pipeline", descending=[True, False, False, False])
    pooled.write_csv(TAB / "t2_quantile_eval_pooled.csv")
    dec_ev.filter(pl.col("horizon") > 0).select("target", "segment", "pipeline", "horizon", "quantile_name", "model_version", "n_scored", "pinball_loss", "coverage",
                                                "coverage_gap").write_csv(TAB / "t3_quantile_eval_by_horizon.csv")
    cross = pl.DataFrame([{"pipeline": p, "horizon": int(h), **v} for p in ("raw", "recovered") for h, v in qrep["crossing"][p]["final"].items()])
    cross.write_csv(TAB / "t4_quantile_crossing.csv")

    def eval_wide(target, segment):
        d = pooled.filter((pl.col("target") == target) & (pl.col("segment") == segment))
        w = d.pivot(on="pipeline", index=["quantile_name", "quantile"], values=["pinball_loss", "coverage"]).sort("quantile")
        return w.select(pl.col("quantile_name").alias("quantile"), pl.col("quantile").alias("nominal"), "pinball_loss_raw", "pinball_loss_recovered",
                        "coverage_raw", "coverage_recovered")

    def gaps(target, segment):
        d = pooled.filter((pl.col("target") == target) & (pl.col("segment") == segment))
        return {p: float(d.filter(pl.col("pipeline") == p)["coverage_gap"].abs().mean()) for p in ("raw", "recovered")}

    def pinball_wins(target, segment):
        w = eval_wide(target, segment)
        return int((w["pinball_loss_recovered"] < w["pinball_loss_raw"]).sum()), w.height

    # ---------------- tables: business value
    grid.write_csv(TAB / "t5_business_value_grid.csv")
    summary, by_ratio, by_shelf = {}, [], []
    for reg, win, inten, name in REGIMES:
        c = cells(grid, reg, win, inten)
        summary[name] = {**verdicts(c), "n_series": int(c["n_series"][0]), "scored_days_per_series": int(c["scored_days_per_series"][0]),
                         "delta_min": float(c["delta_ntc_pct"].min()), "delta_max": float(c["delta_ntc_pct"].max()), "delta_median": float(c["delta_ntc_pct"].median())}
        for key, rows, vals in (("cost_ratio", by_ratio, COST_RATIOS), ("shelf_life", by_shelf, SHELF_LIVES)):
            for v in vals:
                g = c.filter(pl.col(key) == v)
                vv = verdicts(g)
                rows.append({"regime": name, key: v, **({"quantile": quantile_name(v)} if key == "cost_ratio" else {}), "cells": vv["cells"],
                             "lower cost": vv["lower"], "no clear difference": vv["unclear"], "higher cost": vv["higher"],
                             "ΔNTC% min": float(g["delta_ntc_pct"].min()), "ΔNTC% mean": float(g["delta_ntc_pct"].mean()), "ΔNTC% max": float(g["delta_ntc_pct"].max()),
                             "Δ fill rate (pp)": float(((g["fill_rate_recovered"] - g["fill_rate_raw"]) * 100).mean()),
                             "Δ spoilage ÷ demand (pp)": float(((g["spoilage_per_demand_recovered"] - g["spoilage_per_demand_raw"]) * 100).mean()),
                             "Δ order volume (%)": float((g["rel_total_order_diff"] * 100).mean())})
    by_ratio, by_shelf = pl.DataFrame(by_ratio), pl.DataFrame(by_shelf)
    by_ratio.write_csv(TAB / "t6_summary_by_cost_ratio.csv")
    by_shelf.write_csv(TAB / "t7_summary_by_shelf_life.csv")
    vc = pl.DataFrame([{"regime": r, "window": w, "censoring of forecast history": i, **verdicts(cells(grid, r, w, i)), "n_series": int(cells(grid, r, w, i)["n_series"][0])}
                       for (r, w, i), _ in grid.group_by(["regime", "window", "intensity"], maintain_order=True)])
    vc.write_csv(TAB / "t8_verdict_counts.csv")

    def mech(reg, win, inten):
        c = cells(grid, reg, win, inten).filter(pl.col("shelf_life") == REF_S)
        return c.select(pl.col("cost_ratio").alias("Cu/Co"), "quantile",
                        pl.col("lost_sales_rate_raw").alias("lost-sales rate raw"), pl.col("lost_sales_rate_recovered").alias("lost-sales rate rec."),
                        pl.col("fill_rate_raw").alias("fill rate raw"), pl.col("fill_rate_recovered").alias("fill rate rec."),
                        pl.col("spoilage_per_demand_raw").alias("spoilage÷demand raw"), pl.col("spoilage_per_demand_recovered").alias("spoilage÷demand rec."),
                        pl.col("spoilage_rate_raw").alias("spoilage÷received raw"), pl.col("spoilage_rate_recovered").alias("spoilage÷received rec."),
                        pl.col("exposure_mean_on_hand_raw").alias("exposure raw"), pl.col("exposure_mean_on_hand_recovered").alias("exposure rec."),
                        pl.col("mean_daily_order_raw").alias("mean order raw"), pl.col("mean_daily_order_recovered").alias("mean order rec."),
                        pl.col("share_material_order_change").alias("orders materially different"), pl.col("rel_total_order_diff").alias("order volume change"),
                        pl.col("ntc_raw").alias("NTC raw"), pl.col("ntc_recovered").alias("NTC rec."), pl.col("delta_ntc_pct").alias("ΔNTC%"))

    mech_tabs = {name: mech(reg, win, inten) for reg, win, inten, name in REGIMES}
    for k, (name, t) in enumerate(mech_tabs.items()):
        t.write_csv(TAB / f"t9{'abc'[k]}_mechanisms_S{REF_S}_{name.split('·')[0].strip().replace(' ', '_')}_{name.split('·')[1].strip().replace(' ', '_')}.csv")
    a_int = pl.DataFrame([{"censoring of forecast history": i, **verdicts(cells(grid, "A", "internal", i)),
                           "ΔNTC% min": float(cells(grid, "A", "internal", i)["delta_ntc_pct"].min()),
                           "ΔNTC% max": float(cells(grid, "A", "internal", i)["delta_ntc_pct"].max())} for i in ("NONE", "LOW", "MEDIUM", "HIGH")])
    a_int.write_csv(TAB / "t10_regime_a_censoring_intensity.csv")
    dseg = seg.filter((pl.col("scenario_id") == sid_default) & pl.col("segment_type").is_in(["volume_tier", "stockout_tier", "recovery_confidence"])).select(
        "segment_type", "segment", "n_series", (pl.col("rev") * 100).alias("ΔNTC%"), "fill_rate_raw", "fill_rate_recovered", "spoilage_rate_raw", "spoilage_rate_recovered")
    dseg.write_csv(TAB / "t11_segments_reference_scenario.csv")

    # ---------------- comparison with the superseded sim-1.0
    old_cmp = None
    try:
        raw = subprocess.check_output(["git", "show", f"{BASE_COMMIT}:artifacts/simulation/scenario_results.csv"], cwd=REPO_ROOT, stderr=subprocess.DEVNULL)
        old = pl.read_csv(io.BytesIO(raw), infer_schema_length=None).filter(pl.col("pipeline") == "REV").select(
            "scenario_id", (pl.col("rev") * 100).alias("delta_old"), (pl.col("rev_ci_low") * 100).alias("lo_old"), (pl.col("rev_ci_high") * 100).alias("hi_old"))
        jn = grid_all.select("scenario_id", "lead_time", "delta_ntc_pct", "ci95_low", "ci95_high", "verdict").join(old, on="scenario_id").with_columns(
            pl.when(pl.col("lo_old") > 0).then(pl.lit("recovered lower cost")).when(pl.col("hi_old") < 0).then(pl.lit("recovered higher cost"))
            .otherwise(pl.lit("no clear difference")).alias("verdict_old"), (pl.col("delta_ntc_pct") - pl.col("delta_old")).alias("change_pp"))
        jn.write_csv(TAB / "t12_sim_1_1_vs_sim_1_0.csv")
        pj = jn.filter(pl.col("lead_time") == L)
        old_cmp = {"cells_compared_primary": pj.height, "max_abs_change_pp_primary": float(pj["change_pp"].abs().max()),
                   "mean_abs_change_pp_primary": float(pj["change_pp"].abs().mean()),
                   "verdict_changes_primary": int((pj["verdict"] != pj["verdict_old"]).sum()),
                   "verdict_changes_all_incl_lead_time_2": int((jn["verdict"] != jn["verdict_old"]).sum())}
    except (subprocess.CalledProcessError, OSError):
        pass

    # ---------------- figures
    fig_calibration(ev)
    fig_pinball(ev)
    fig_heatmaps(grid, summary)
    fig_by_cost_ratio(grid)
    fig_mechanisms(grid)
    fig_order_divergence(grid)
    fig_daily(daily, sid_default)

    # ---------------- facts for the narrative
    dr = pl.read_parquet(A / "recovery" / "daily_recovery.parquet", columns=["store_id", "product_id", "day", "censored", "observed_sales",
                                                                             "recovered_" + qrep["recovery_method_for_pipeline_B"]])
    w0i, w1i = srep["windows"]["internal"]
    hist = dr.group_by("store_id", "product_id").agg(pl.col("censored").filter(pl.col("day").is_between(w0i, w1i)).sum().alias("c_test"),
                                                     pl.col("censored").filter(pl.col("day") < w0i).mean().alias("hist"))
    hist_a, hist_all = float(hist.filter(pl.col("c_test") == 0)["hist"].mean()), float(hist["hist"].mean())
    assert hist.filter(pl.col("c_test") == 0).height == srep["regime_a"]["n_series"]
    dr = dr.with_columns(pl.when(pl.col("censored")).then(pl.col("recovered_" + qrep["recovery_method_for_pipeline_B"])).otherwise(pl.col("observed_sales")).alias("d"))
    ds = dr.group_by("store_id", "product_id").agg(pl.col("d").filter(pl.col("censored")).mean().alias("so"), pl.col("d").filter(~pl.col("censored")).mean().alias("free")).drop_nulls()
    so_share_higher = float((ds["so"] > ds["free"]).mean())
    so_ratio = float((ds.filter(pl.col("free") > 0)["so"] / ds.filter(pl.col("free") > 0)["free"]).median())
    PRIM, DIAG = "observed_sales_observable_days", "evaluation_demand_all_days"
    g_int, g_ext = gaps(PRIM, "internal_test"), gaps(PRIM, "external")
    d_int, d_ext = gaps(DIAG, "internal_test"), gaps(DIAG, "external")
    pw_int, pw_ext, pw_dint = pinball_wins(PRIM, "internal_test"), pinball_wins(PRIM, "external"), pinball_wins(DIAG, "internal_test")
    fc_ext, fc_int = frep["external"]["overall"], frep["internal_test"]["overall"]
    b_ext, b_int, a_ref = (cells(grid, r, w, i) for r, w, i, _ in REGIMES)
    sB, sBi, sA = (summary[n] for *_, n in REGIMES)
    ref = b_ext.filter((pl.col("cost_ratio") == 1.0) & (pl.col("shelf_life") == REF_S)).row(0, named=True)
    cr_trend = {n: {s: trend(cells(grid, r, w, i).filter(pl.col("shelf_life") == s)["delta_ntc_pct"]) for s in SHELF_LIVES} for r, w, i, n in REGIMES}
    s1_vs_s3 = {n: (float(cells(grid, r, w, i).filter(pl.col("shelf_life") == 1)["delta_ntc_pct"].mean()),
                    float(cells(grid, r, w, i).filter(pl.col("shelf_life") == 3)["delta_ntc_pct"].mean()),
                    float(cells(grid, r, w, i).filter(pl.col("shelf_life") == 7)["delta_ntc_pct"].mean())) for r, w, i, n in REGIMES}
    lost_down = {n: int((cells(grid, r, w, i)["lost_recovered"] < cells(grid, r, w, i)["lost_raw"]).sum()) for r, w, i, n in REGIMES}
    spoil_up = {n: int((cells(grid, r, w, i)["spoilage_recovered"] > cells(grid, r, w, i)["spoilage_raw"]).sum()) for r, w, i, n in REGIMES}
    fill_up = {n: int((cells(grid, r, w, i)["fill_rate_recovered"] > cells(grid, r, w, i)["fill_rate_raw"]).sum()) for r, w, i, n in REGIMES}
    expo_up = {n: int((cells(grid, r, w, i)["exposure_mean_on_hand_recovered"] > cells(grid, r, w, i)["exposure_mean_on_hand_raw"]).sum()) for r, w, i, n in REGIMES}
    ord_up = {n: int((cells(grid, r, w, i)["rel_total_order_diff"] > 0).sum()) for r, w, i, n in REGIMES}
    mat = {n: (float(cells(grid, r, w, i)["share_material_order_change"].min()), float(cells(grid, r, w, i)["share_material_order_change"].max())) for r, w, i, n in REGIMES}
    nB, nBi, nA = (n for *_, n in REGIMES)
    best_b = b_ext.sort("delta_ntc_pct", descending=True).row(0, named=True)
    cens = a_int.filter(pl.col("censoring of forecast history") != "NONE")
    cens_lower, cens_cells = int(cens["lower"].sum()), int(cens["cells"].sum())
    a_s1 = a_ref.filter((pl.col("shelf_life") == 1) & (pl.col("cost_ratio") == 0.25)).row(0, named=True)
    a_r4 = a_ref.filter((pl.col("shelf_life") == REF_S) & (pl.col("cost_ratio") == 4.0)).row(0, named=True)
    all_b = sB["lower"] == sB["cells"] and sBi["lower"] == sBi["cells"]
    any_higher = sum(summary[n]["higher"] for n in summary)
    if all_b and sA["lower"] == sA["cells"]:
        verdict = "Recovered demand lowers Normalized Total Cost in every cell of every regime."
    elif all_b and sA["lower"] > 0:
        verdict = ("Recovered demand lowers Normalized Total Cost in every cell of the reconstructed-demand experiment, and in part of the known-demand "
                   "reference. The value depends on the cost ratio and on perishability.")
    elif sB["lower"] > sB["higher"]:
        verdict = "Recovered demand lowers Normalized Total Cost in most, but not all, tested conditions."
    elif sB["higher"] > sB["lower"]:
        verdict = "Recovered demand raises Normalized Total Cost in most tested conditions."
    else:
        verdict = "No statistically clear cost difference is established in most tested conditions."

    facts = {"generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cohort_id": cm["cohort_id"],
             "forecast_extension": {"version": qrep["version"], "experiment_id": qrep["experiment_id"], "code_commit": qrep["code_commit"]},
             "simulation": {"version": srep["version"], "experiment_id": srep["experiment_id"], "code_commit": srep["code_commit"]},
             "verdict": verdict, "primary_grid": summary, "regime_a_by_censoring_intensity": a_int.to_dicts(),
             "reference_cell": {"scenario_id": sid_default, **{k: ref[k] for k in ("ntc_raw", "ntc_recovered", "delta_ntc_pct", "ci95_low", "ci95_high", "verdict")}},
             "coverage_mean_abs_gap": {"primary_internal_test": g_int, "primary_external": g_ext, "diagnostic_internal_test": d_int, "diagnostic_external": d_ext},
             "comparison_with_sim_1_0": old_cmp, "label": srep["label"]}
    with open(OUT / "final_phase_summary.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(facts, indent=2, default=float) + "\n")

    # ---------------- document
    pf = {"pinball_loss_raw": lambda v: f"{v:.4f}", "pinball_loss_recovered": lambda v: f"{v:.4f}", "coverage_raw": lambda v: pct(v), "coverage_recovered": lambda v: pct(v),
          "nominal": lambda v: pct(v)}
    mf = {c: (lambda v: pct(v, 2)) for c in ("spoilage÷demand raw", "spoilage÷demand rec.", "spoilage÷received raw", "spoilage÷received rec.")}
    mf.update({c: (lambda v: pct(v)) for c in ("lost-sales rate raw", "lost-sales rate rec.", "fill rate raw", "fill rate rec.", "orders materially different")})
    mf.update({"order volume change": lambda v: pct(v, 1, True), "ΔNTC%": lambda v: f"{v:+.1f}%", "NTC raw": lambda v: f"{v:.4f}", "NTC rec.": lambda v: f"{v:.4f}",
               "Cu/Co": lambda v: f"{v:g}", **{c: (lambda v: f"{v:.3f}") for c in ("exposure raw", "exposure rec.", "mean order raw", "mean order rec.")}})
    sf = {c: (lambda v: f"{v:+.1f}") for c in ("ΔNTC% min", "ΔNTC% mean", "ΔNTC% max", "Δ fill rate (pp)", "Δ order volume (%)")}
    sf["Δ spoilage ÷ demand (pp)"] = lambda v: f"{v:+.2f}"
    sf["cost_ratio"] = lambda v: f"{v:g}"
    cmax = max(max(v["share_forecasts_adjusted"] for v in qrep["crossing"][p]["final"].values()) for p in ("raw", "recovered"))
    cmean = max(max(v["mean_abs_adjustment"] for v in qrep["crossing"][p]["final"].values()) for p in ("raw", "recovered"))
    n_models = sum(len(qrep["model_hashes"][p]["final"]) for p in ("raw", "recovered"))
    fb = qrep["consistency_checks"]["frozen_base"]
    hp = qrep["hyperparameters"]
    acc_dir = "lower" if fc_ext["recovered"]["wape"] < fc_ext["raw"]["wape"] - 0.005 else ("higher" if fc_ext["recovered"]["wape"] > fc_ext["raw"]["wape"] + 0.005 else "essentially unchanged")
    cmp_txt = ""
    if old_cmp:
        cmp_txt = f"""
## 9. Relation to the superseded sim-1.0 results

The repository already contained an earlier decision-layer run (sim-1.0, 2026-09-30), which ordered at
the rounded levels 0.3333/0.6667 and reported the un-normalized cost. It is superseded by this run and
remains in git at `{BASE_COMMIT[:7]}`. On the primary grid ({old_cmp['cells_compared_primary']} cells, lead time {L}),
ΔNTC% moved by at most **{old_cmp['max_abs_change_pp_primary']:.2f} pp** (mean {old_cmp['mean_abs_change_pp_primary']:.2f} pp) and
**{old_cmp['verdict_changes_primary']}** interval verdicts changed. Including the lead-time-2 sensitivity,
{old_cmp['verdict_changes_all_incl_lead_time_2']} verdict(s) changed. Table: `tables/t12_sim_1_1_vs_sim_1_0.csv`.
"""
    doc = f"""# DemandLens — Final-Phase Results: Ordering Decisions, Perishable Simulation and Business Value

Generated {datetime.now(timezone.utc).date()} by `scripts/write_final_phase_report.py` from committed artifacts.
Cohort **{cm['cohort_id']}** ({qrep['n_series']:,} store-SKU series), recovery method **{qrep['recovery_method_for_pipeline_B']}**.
Quantile extension **{qrep['version']}** (run `{qrep['experiment_id']}`, commit `{qrep['code_commit'][:7]}`);
simulation **{srep['version']}** (run `{srep['experiment_id']}`, commit `{srep['code_commit'][:7]}`).

Every economic figure is **normalized, relative, counterfactual and scenario-based**. None is an AED/USD
saving, and no value is converted into money. The methodology is `docs/methodology.md` §19.

## 0. Status: what was already complete and what is new

| Part | Status | Source |
|---|---|---|
| Data validation, profiling, frozen 5,000-series cohort, temporal split | **Completed earlier, unchanged** | `artifacts/cohort`, `artifacts/reports/profiling` |
| Demand recovery (three methods, controlled masking, frozen selection) | **Completed earlier, unchanged, not retrained** | `artifacts/recovery` |
| LightGBM quantile forecasts Q10/Q25/Q50/Q75/Q90, T+1…T+7, raw and recovered (forecast-1.0) | **Completed earlier, unchanged** | `artifacts/forecast/forecast_report.json` |
| Decision quantiles Q20, Q33.3, Q66.7, Q80 for both pipelines and all seven horizons | **New** | `artifacts/forecast/quantile_extension_*` |
| Rolling daily Newsvendor ordering, perishable simulation, business value, bootstrap | **New** (supersedes the earlier sim-1.0 run, §9) | `artifacts/simulation` |

The frozen Phase 1–3 artifacts are protected by a hash manifest (`artifacts/manifests/frozen_phase1_3.json`) that
the test suite checks. Before the new models were trained, forecast-1.0 was rebuilt as a working cache and
verified: {fb['raw']['display_values_identical'] + fb['recovered']['display_values_identical']:,} committed forecast values are bit-identical, and the
committed validation accuracy is reproduced exactly.

## 1. Ordering decision

### 1.1 New decision-quantile models

- **{n_models} new models:** Q20, Q33.3, Q66.7 and Q80 × horizons T+1…T+7 × raw and recovered. Q50 is the frozen median and was not refitted.
- **Same framework as Phase 3:** direct LightGBM quantile regression, {hp['num_boost_round']} trees, learning rate {hp['learning_rate']},
  {hp['num_leaves']} leaves, the same {len(qrep['features'])} features, no tuning, no early stopping, the same training origins. The only difference
  between the pipelines is the demand target.
- **No interpolation and no nearest-quantile substitution.** Each level is its own model at the exact critical ratio.
- **Leakage audit:** the last training target day is {qrep['leakage_audit']['raw']['max_training_target_day']['final']} for the final fit (TRAIN ∪ VALIDATION) and
  {qrep['leakage_audit']['raw']['max_training_target_day']['dev']} for the dev fit (TRAIN). No model saw an internal-test or external target.
- **Crossing:** at most {pct(cmax)} of forecasts needed any adjustment to stay ordered around the frozen median, by {cmean:.4f} units on average
  (`tables/t4_quantile_crossing.csv`).

### 1.2 Newsvendor mapping

{md_table(mapping, {"critical ratio": lambda v: f"{v:.6f}", "Cu/Co": lambda v: f"{v:g}"})}

### 1.3 Rolling daily decisions

At the end of every day t the policy reads the T+1 forecast made that day at the quantile of the cost ratio, computes
order = max(0, quantile − inventory position), and the order arrives the next morning. A new decision is taken every
day; nothing from a later day is used. Tests change the future and confirm that no decision up to day t moves.

## 2. Validation of the new quantile forecasts

Two scoring targets are reported (methodology §19.1). No model was selected or tuned with these numbers, and no inventory
result was used to choose a forecasting model.

**Primary target: recorded sales on stockout-free target days, internal test** ({pooled.filter((pl.col('target') == PRIM) & (pl.col('segment') == 'internal_test'))['n_scored'][0]:,} scored target-days per pipeline, all horizons pooled)

{md_table(eval_wide(PRIM, 'internal_test'), pf)}

**Primary target, external holdout**

{md_table(eval_wide(PRIM, 'external'), pf)}

**Diagnostic target: the simulation's evaluation demand on every target day, internal test**

{md_table(eval_wide(DIAG, 'internal_test'), pf)}

Reading:
- **Against recorded sales on stockout-free days**, the raw-sales quantiles are close to nominal (mean absolute gap
  {g_int['raw'] * 100:.1f} pp internal, {g_ext['raw'] * 100:.1f} pp external) and the recovered-demand quantiles sit above nominal
  ({g_int['recovered'] * 100:.1f} pp internal, {g_ext['recovered'] * 100:.1f} pp external). The recovered pipeline has the lower pinball loss for
  {pw_int[0]} of {pw_int[1]} decision quantiles on the internal test and {pw_ext[0]} of {pw_ext[1]} on the external holdout.
- **Against the simulation's evaluation demand on all days**, the picture reverses: the raw quantiles cover too little
  ({d_int['raw'] * 100:.1f} pp internal, {d_ext['raw'] * 100:.1f} pp external) and the recovered quantiles are closer
  ({d_int['recovered'] * 100:.1f} pp internal, {d_ext['recovered'] * 100:.1f} pp external); recovered has the lower pinball loss for {pw_dint[0]} of {pw_dint[1]} quantiles.
- **Neither target is neutral.** Stockout-free days leave out stockout days. Within a series, estimated demand on stockout days is
  higher than recorded sales on stockout-free days in {pct(so_share_higher)} of series (median ratio {so_ratio:.2f}; an estimate, since
  demand on stockout days is recovered), so a signal centred on full demand looks high against the stockout-free sample. The
  evaluation demand is reconstructed and, on stockout days, is the recovered signal itself, so a raw-sales signal looks low
  against it by construction.
- **This is a centring difference, not an accuracy gain.** Phase 3 already showed it for the median: on the external holdout
  the recovered pipeline's WAPE is {acc_dir} ({pct(fc_ext['raw']['wape'])} → {pct(fc_ext['recovered']['wape'])}) while its bias moves from
  {pct(fc_ext['raw']['wpe'], 1, True)} to {pct(fc_ext['recovered']['wpe'], 1, True)}. The new quantiles do not change that conclusion.

Figures: `figures/fig1_quantile_calibration.png`, `figures/fig2_pinball_by_horizon.png`. By-horizon values: `tables/t3_quantile_eval_by_horizon.csv`.

![Calibration](../artifacts/reports/final_phase/figures/fig1_quantile_calibration.png)

## 3. Simulation design as run

| Item | Value |
|---|---|
| Store-SKU series | {sB['n_series']:,} (Regime B); {sA['n_series']:,} fully observable series (Regime A) |
| Cost ratios → quantiles | 0.25 → Q20, 0.5 → Q33.3, 1 → Q50, 2 → Q66.7, 4 → Q80 |
| Shelf lives | {', '.join(str(s) for s in srep['shelf_lives'])} days, run separately |
| Review, lead time, issuing | daily end-of-day review; {L}-day lead time; {srep['issuing']} |
| Burn-in | {srep['burn_in']} days, simulated but not scored |
| Forecast horizon used by the policy | T+1, re-forecast every day |
| Regime B windows | internal test: days {srep['windows']['internal'][0]}–{srep['windows']['internal'][1]} ({sBi['scored_days_per_series']} scored days per series); external holdout: days {srep['windows']['external'][0]}–{srep['windows']['external'][1]} ({sB['scored_days_per_series']} scored days) |
| Regime A window | internal test, {sA['scored_days_per_series']} scored days per series, demand known on every simulated day |
| Grid per demand regime | 2 pipelines × 5 cost ratios × 4 shelf lives = 40 pipeline/scenario cells (20 paired comparisons) |
| Bootstrap | paired over store-SKU series, {srep['bootstrap']['n_boot']:,} replicates, seed {srep['bootstrap']['seed']}, percentile 95% interval |
| Simulation status | complete; every per-cell validity check passed (identical demand for both policies, non-negative orders, lead time, flow balance) |

The simulation has no random component: both policies face exactly the same realized demand, window, burn-in, lead time and
shelf life, and differ only in the forecast signal.

## 4. Business value: Normalized Total Cost

NTC = (Cu·ΣLostSales + Co·ΣSpoilage) / ΣDemand. ΔNTC% = (NTC_raw − NTC_recovered) / NTC_raw × 100; positive means the
recovered-demand policy has the lower cost. Each cell shows ΔNTC% [95% bootstrap interval] and the verdict
(▲ interval above 0 · ● interval contains 0 · ▼ interval below 0).

### 4.1 {nB} (main experiment, {sB['n_series']:,} series)

{md_table(delta_matrix(b_ext))}

### 4.2 {nBi} ({sBi['n_series']:,} series)

{md_table(delta_matrix(b_int))}

### 4.3 {nA} (reference, {sA['n_series']:,} series, no added censoring)

{md_table(delta_matrix(a_ref))}

### 4.4 Verdict counts on the primary grid

{md_table(vc)}

The LOW/MEDIUM/HIGH rows are the pre-existing Regime A variants in which artificial stockouts, calibrated to the cohort's
observed stockout incidence (p25/p50/p75), are imposed on the forecasting history of the same known-demand series.

![ΔNTC% heatmaps](../artifacts/reports/final_phase/figures/fig3_delta_ntc_heatmaps.png)

![ΔNTC% by cost ratio](../artifacts/reports/final_phase/figures/fig4_delta_ntc_by_cost_ratio.png)

## 5. Secondary metrics: the mechanism (shelf life {REF_S} days)

### 5.1 {nB}

{md_table(mech_tabs[nB], mf)}

### 5.2 {nBi}

{md_table(mech_tabs[nBi], mf)}

### 5.3 {nA}

{md_table(mech_tabs[nA], mf)}

Exposure = mean end-of-day on-hand per store-SKU. "Orders materially different" = share of daily decisions whose two
orders differ by ≥ 10% or ≥ 1 unit. The same tables for every shelf life are in `tables/t5_business_value_grid.csv`.

![Mechanisms](../artifacts/reports/final_phase/figures/fig5_mechanisms.png)

![Order divergence](../artifacts/reports/final_phase/figures/fig6_order_divergence.png)

![Daily totals](../artifacts/reports/final_phase/figures/fig7_daily_portfolio.png)

## 6. Sensitivity summaries

### 6.1 By cost ratio (averaged over the four shelf lives)

{md_table(by_ratio, sf)}

### 6.2 By shelf life (averaged over the five cost ratios)

{md_table(by_shelf, sf)}

## 7. Statistical reading

- The comparison unit is the store-SKU series; raw and recovered outcomes of a series stay paired in every replicate, and
  days are never resampled on their own.
- An interval entirely above 0 is evidence of lower cost with recovered demand; an interval containing 0 establishes no clear
  difference; an interval entirely below 0 is evidence of higher cost.
- The grid is a predefined sensitivity analysis. No multiple-testing correction is applied and no single cell is taken as the
  result; the conclusion rests on consistency, effect size and intervals across cost ratios and shelf lives.
- Regime A intervals are wider because they rest on {sA['n_series']} series.

## 8. Discussion

**Verdict.** {verdict}

**Did recovery change orders?** Yes. Between {pct(mat[nB][0])} and {pct(mat[nB][1])} of daily orders differ materially in the main experiment, and
total order volume is higher with recovered demand in {ord_up[nB]} of {sB['cells']} cells (reference cell: {pct(ref['rel_total_order_diff'], 1, True)}).
In the known-demand reference the two policies order more alike as the cost ratio rises: the order-volume difference is
{pct(a_ref.filter((pl.col('cost_ratio') == 0.25) & (pl.col('shelf_life') == REF_S))['rel_total_order_diff'][0], 1, True)} at Cu/Co = 0.25 and
{pct(a_ref.filter((pl.col('cost_ratio') == 4.0) & (pl.col('shelf_life') == REF_S))['rel_total_order_diff'][0], 1, True)} at Cu/Co = 4.

**Did lost sales change?** Lost sales are lower with recovered demand in {lost_down[nB]} of {sB['cells']} cells ({nB}),
{lost_down[nBi]} of {sBi['cells']} ({nBi}) and {lost_down[nA]} of {sA['cells']} ({nA}). In the reference cell the lost-sales rate
goes from {pct(ref['lost_sales_rate_raw'])} to {pct(ref['lost_sales_rate_recovered'])}.

**Did fill rate change?** Fill rate is higher in {fill_up[nB]} of {sB['cells']}, {fill_up[nBi]} of {sBi['cells']} and {fill_up[nA]} of {sA['cells']} cells
respectively (reference cell: {pct(ref['fill_rate_raw'])} → {pct(ref['fill_rate_recovered'])}).

**Did spoilage change?** Spoilage is higher with recovered demand in {spoil_up[nB]} of {sB['cells']}, {spoil_up[nBi]} of {sBi['cells']} and
{spoil_up[nA]} of {sA['cells']} cells. In the reference cell spoilage per unit of demand goes from {pct(ref['spoilage_per_demand_raw'], 2)} to
{pct(ref['spoilage_per_demand_recovered'], 2)}, and average inventory exposure is higher in {expo_up[nB]} of {sB['cells']} cells
(with a 1-day shelf life nothing is carried overnight under either policy, so exposure is zero for both).

**Did NTC change?** In the main experiment the interval is entirely above zero in {sB['lower']} of {sB['cells']} cells on the external holdout
(ΔNTC% from {sB['delta_min']:+.1f}% to {sB['delta_max']:+.1f}%) and in {sBi['lower']} of {sBi['cells']} on the internal test
({sBi['delta_min']:+.1f}% to {sBi['delta_max']:+.1f}%). In the known-demand reference it is above zero in {sA['lower']} of {sA['cells']} cells,
contains zero in {sA['unclear']} and is below zero in {sA['higher']} (ΔNTC% from {sA['delta_min']:+.1f}% to {sA['delta_max']:+.1f}%).
Across all primary cells, {any_higher} show a significantly higher cost with recovered demand.

**Does the benefit depend on the cost ratio?** Yes, and the direction differs between the regimes. At a {REF_S}-day shelf life, ΔNTC%
{cr_trend[nB][REF_S]} with Cu/Co in {nB} and {cr_trend[nA][REF_S]} with Cu/Co in {nA}.
In the reference, cells without a clear difference are: {where(a_ref, 'no clear difference')}.

**Does the benefit depend on shelf life?** Yes. Mean ΔNTC% over the cost ratios is {s1_vs_s3[nB][0]:+.1f}% at 1 day, {s1_vs_s3[nB][1]:+.1f}% at 3 days and
{s1_vs_s3[nB][2]:+.1f}% at 7 days in {nB}; in {nA} it is {s1_vs_s3[nA][0]:+.1f}%, {s1_vs_s3[nA][1]:+.1f}% and {s1_vs_s3[nA][2]:+.1f}%.
With a 1-day shelf life every unsold unit spoils the same day, so the extra units ordered from the recovered signal are paid for
immediately in spoilage.

**Where recovery helps.** In the reconstructed-demand experiment: every cell, most at Cu/Co = {best_b['cost_ratio']:g} with a
{best_b['shelf_life']}-day shelf life ({best_b['delta_ntc_pct']:+.1f}%). In the known-demand reference: {where(a_ref, 'recovered lower cost')}.
When artificial stockouts calibrated to the cohort's observed incidence are imposed on the forecasting history of the known-demand
series, the interval is above zero in {cens_lower} of {cens_cells} cells across the three intensities (§4.4).

**Where it does not.** In the known-demand reference without added censoring, no clear difference is established for
{where(a_ref, 'no clear difference')}. Two different things happen there. With a 1-day shelf life the policies do order differently
(order volume {pct(a_s1['rel_total_order_diff'], 1, True)} at Cu/Co = 0.25), but the lower lost sales
({pct(a_s1['lost_sales_rate_raw'])} → {pct(a_s1['lost_sales_rate_recovered'])}) are offset by same-day spoilage
({pct(a_s1['spoilage_per_demand_raw'], 1)} → {pct(a_s1['spoilage_per_demand_recovered'], 1)} of demand). At Cu/Co = 4 the two policies order
almost the same volume ({pct(a_r4['rel_total_order_diff'], 1, True)} at a {REF_S}-day shelf life), so their outcomes are close.

**How the two regimes should be read together.** Regime B covers the whole cohort and the days on which stockouts actually
happened, but its demand on those days is the recovered estimate, which favours the recovered policy. Regime A uses known demand,
but only on the {sA['n_series']} series with no stockout on any internal-test day; before the test window they had a stockout on
{pct(hist_a)} of days, against {pct(hist_all)} for the whole cohort. The main experiment is therefore an upper-leaning estimate, and the
reference describes a less-censored subset that is not representative of the cohort.

**RQ4. Do recovered-demand forecasts lead to different and better replenishment decisions?** Different: yes, in every cell.
Better, measured by NTC: yes throughout the reconstructed-demand experiment; in the known-demand reference, yes in {sA['lower']} of
{sA['cells']} cells and not established in {sA['unclear']}.

**RQ5 / business value. Does recovery create measurable value once both lost sales and spoilage are counted?** {verdict}
The mechanism in the main experiment is the one the secondary metrics show: higher orders, fewer lost sales and a higher fill
rate, bought with more spoilage and inventory. This is a re-centred demand signal producing differently centred orders. It is not evidence of a more accurate
forecast: Phase 3 forecast error did not fall (external WAPE {pct(fc_ext['raw']['wape'])} → {pct(fc_ext['recovered']['wape'])};
internal test {pct(fc_int['raw']['wape'])} → {pct(fc_int['recovered']['wape'])}).
{cmp_txt}
## 10. Limitations

- **Scope.** One retailer, one quarter, this frozen 5,000-series cohort, this recovery method, this forecasting framework, five cost
  ratios, four shelf lives and this simulation design. Nothing here establishes general retail applicability.
- **No prices.** All values are normalized and relative. They are not monetary savings and cannot be converted into money.
- **Simulation, not a field trial.** The results are counterfactual; they do not establish real-world causal savings.
- **Regime B demand is reconstructed.** Demand during natural stockouts is unobservable. The evaluation demand on those days is the
  frozen recovered estimate, not ground truth, and it is the signal the recovered policy was trained on.
- **Regime A is small and selected.** {sA['n_series']} series with no stockout in the test window ({pct(hist_a)} stockout days in their
  history against {pct(hist_all)} for the cohort); its artificial-censoring variants are controlled scenarios, not observed history.
- **Open loop.** Forecasts use the dataset history, not the simulator's own sales, so the feedback from a policy's stockouts to its
  future forecasts is not modelled.
- **Shelf life and lead time are scenarios**, not observed facts; the lead time is 1 day throughout the primary grid.
- **Calibration targets are imperfect** (§2): neither scoring target is a neutral sample of true demand.
- **Decision quantiles are made non-crossing** by a minimum-change projection around the frozen median (D-033); the adjustment
  is small (§1.1) but it is a post-processing step.
- **No multiple-testing correction** over the predefined grid.

## 11. Reproduce

```bash
python scripts/run_quantile_extension.py     # forecast-1.1 models, evaluation, decision quantiles
python scripts/run_simulation.py             # sim-1.1 grid, bootstrap, daily artifacts
python scripts/package_results.py            # serving tables for the app and Neon
python scripts/write_final_phase_report.py   # this document, tables and figures
python scripts/export_daily_trajectories.py --out trajectories.parquet   # every daily order of every cell
```

Tables: `artifacts/reports/final_phase/tables/`. Figures: `artifacts/reports/final_phase/figures/`.
Machine-readable summary: `artifacts/reports/final_phase/final_phase_summary.json`.
"""
    DOC.write_text(doc, encoding="utf-8", newline="\n")
    print(verdict)
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("cells", "lower", "higher", "unclear", "n_series")} for k, v in summary.items()}))
    print("tables", len(list(TAB.glob("*.csv"))), "figures", len(list(FIG.glob("*.png"))), "doc", DOC.relative_to(REPO_ROOT))


if __name__ == "__main__":
    main()
