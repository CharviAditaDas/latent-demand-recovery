import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import story as S  # noqa: E402
from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import fmt_num, fmt_pct  # noqa: E402

repo = Repository()
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
runs = repo.table("simulation_runs").merge(repo.table("scenarios"), on="scenario_id")

ui.page_header(st, "Decision", "06", "Scenario Lab", "When does recovered-demand replenishment create business value?",
               "Value depends on how costly a lost sale is relative to waste, how long products last and how fast replenishment arrives. "
               "Explore every tested combination. Significance comes only from the 95% bootstrap confidence intervals.")

with st.container(border=True):
    ui.render(st, '<div class="ldr-crumb" style="margin-bottom:0">Operating conditions</div>')
    c1, c2, c3, c4 = st.columns([1.3, 1, 1.4, .9])
    regime = c1.segmented_control("Evaluation regime", ["B", "A"], default="B", key="sl_regime",
                                  format_func=lambda r: "B · Reconstructed demand" if r == "B" else "A · Known demand (controlled)") or "B"
    windows = ["external", "internal"] if regime == "B" else ["internal"]
    window = c2.segmented_control("Window", windows, default=windows[0], key=f"sl_win_{regime}",
                                  format_func=lambda w: "External holdout" if w == "external" else "Internal test") or windows[0]
    intens = ["NONE"] if regime == "B" else ["NONE", "LOW", "MEDIUM", "HIGH"]
    inten = c3.segmented_control("Censoring intensity", intens, default="NONE", key=f"sl_int_{regime}",
                                 format_func=lambda x: {"NONE": "None", "LOW": "Low", "MEDIUM": "Medium", "HIGH": "High"}[x],
                                 help="Regime A only: artificial stockouts imposed on the forecasting history, calibrated to observed stockout patterns.") or "NONE"
    lead = c4.segmented_control("Lead time", [1, 2], default=1, key="sl_lead", format_func=lambda x: f"{x} day") or 1

if regime == "B":
    ui.callout(st, f"<b>{ui.tip('Regime B')}: reconstructed-demand counterfactual.</b> Demand is observed on stockout-free days and recovered otherwise. "
                   "The recovered pipeline is evaluated partly against its own signal, so values lean optimistic. Compare with Regime A.", "warn")
else:
    ui.callout(st, f"<b>{ui.tip('Regime A')}: known demand, controlled.</b> Only store-SKUs whose test days were fully observable are used, so true demand is "
                   "known. Artificial stockouts at the chosen intensity are imposed on the history the forecasts learn from. No historical inventory is reconstructed.", "info")

g = sv[(sv.regime == regime) & (sv.window_name == window) & (sv.intensity == inten) & (sv.lead_time == lead)]
if not len(g):
    ui.empty_state(st, "No scenario result exists for this combination")
    st.stop()

ratios = sorted(g.cost_ratio.unique())
shelves = sorted(g.shelf_life.unique())
z, txt, hov = [], [], []
sym = {"positive": "▲", "negative": "▼", "uncertain": "●", "unavailable": ""}
for s in shelves:
    zr, tr, hr = [], [], []
    for r in ratios:
        row = g[(g.shelf_life == s) & (g.cost_ratio == r)]
        if len(row):
            row = row.iloc[0]
            st_ = S.cell_status(row.rev_ci_low, row.rev_ci_high)
            zr.append(row.rev)
            tr.append(f"<b>{row.rev:+.1%}</b><br>{sym[st_]}")
            hr.append(f"Cu/Co {r:g} · shelf life {s} d<br>REV {row.rev:+.1%} (95% CI {row.rev_ci_low:+.1%} to {row.rev_ci_high:+.1%})<br>{st_}")
        else:
            zr.append(None)
            tr.append("")
            hr.append("")
    z.append(zr)
    txt.append(tr)
    hov.append(hr)
m = max(abs(v) for row in z for v in row if v is not None) or 1
fig = go.Figure(go.Heatmap(z=z, x=[f"{r:g}" for r in ratios], y=[f"{s} day{'' if s == 1 else 's'}" for s in shelves], text=txt, texttemplate="%{text}",
                           customdata=hov, hovertemplate="%{customdata}<extra></extra>", zmin=-m, zmax=m,
                           colorscale=[[0, "#DC2626"], [0.5, "#FFFFFF"], [1, "#059669"]], showscale=False,
                           textfont=dict(size=11), xgap=2, ygap=2))
fig.update_xaxes(title="Lost-sale vs spoilage cost (Cu/Co)", side="bottom")
fig.update_yaxes(title="Shelf life (scenario)", autorange="reversed")
counts = S.grid_counts(g)
ui.chart(st, ui.style_fig(fig, f"Recovered demand lowers normalized cost with significance in {counts['ci_pos']} of {counts['n']} conditions", 420, legend_top=False))
ui.render(st, '<div class="ldr-legend"><span>▲ positive: 95% CI above zero</span><span>● uncertain: CI includes zero</span>'
              '<span>▼ negative: CI below zero</span><span>' + ui.tip("REV", "What is REV?") + "</span></div>")

ui.section(st, "What does this mean?", "Inspect one operating condition")
p1, p2 = st.columns(2)
ratio = p1.select_slider("Cu/Co", ratios, value=1.0 if 1.0 in ratios else ratios[0], key="sl_cell_ratio")
shelf = p2.select_slider("Shelf life (days)", shelves, value=3 if 3 in shelves else shelves[0], key="sl_cell_shelf")
cell = g[(g.cost_ratio == ratio) & (g.shelf_life == shelf)]
rr = runs[runs.scenario_id.isin(cell.scenario_id)].set_index("pipeline")
if not len(cell) or not {"raw", "recovered"} <= set(rr.index):
    ui.empty_state(st, "No supported result is available for this selection")
else:
    cell = cell.iloc[0]
    st_ = S.cell_status(cell.rev_ci_low, cell.rev_ci_high)
    tone = {"positive": "pos", "negative": "neg", "uncertain": "warn"}.get(st_, "neutral")
    meaning = {"positive": "The recovered-demand policy has significantly lower normalized cost here.",
               "negative": "The recovered-demand policy has significantly higher normalized cost here.",
               "uncertain": "The difference is not distinguishable from zero. Recovery adds no reliable value under these conditions."}.get(st_, "")
    ui.kpis(st, [{"label": "Recovery value · ΔNTC%", "value": fmt_pct(cell.rev, signed=True), "tone": tone, "term": "REV",
                  "meaning": f"95% CI {fmt_pct(cell.rev_ci_low, signed=True)} to {fmt_pct(cell.rev_ci_high, signed=True)}. {meaning}"},
                 {"label": "Orders changed", "value": fmt_pct(cell.share_decisions_material_order_change), "tone": "rec",
                  "meaning": "Daily decisions where the two signals give materially different orders."},
                 {"label": "Store-SKUs better off", "value": fmt_pct(cell.share_series_rev_positive), "tone": "neutral",
                  "meaning": "Share of individual store-SKUs whose own REV is positive."}])
    ui.compares(st, [
        {"label": "Fill rate", "raw": fmt_pct(rr.loc["raw", "fill_rate"]), "rec": fmt_pct(rr.loc["recovered", "fill_rate"]),
         "chip": ui.delta_chip(rr.loc["raw", "fill_rate"], rr.loc["recovered", "fill_rate"], "higher")},
        {"label": "Lost sales", "raw": fmt_num(rr.loc["raw", "lost"], 0), "rec": fmt_num(rr.loc["recovered", "lost"], 0),
         "chip": ui.delta_chip(rr.loc["raw", "lost"], rr.loc["recovered", "lost"], "lower", kind="num", digits=0)},
        {"label": "Spoilage", "raw": fmt_num(rr.loc["raw", "spoilage"], 0), "rec": fmt_num(rr.loc["recovered", "spoilage"], 0),
         "chip": ui.delta_chip(rr.loc["raw", "spoilage"], rr.loc["recovered", "spoilage"], "lower", kind="num", digits=0)},
        {"label": "Normalized Total Cost", "raw": fmt_num(rr.loc["raw", "ntc_normalized"], 4), "rec": fmt_num(rr.loc["recovered", "ntc_normalized"], 4), "term": "NTC",
         "chip": ui.delta_chip(rr.loc["raw", "ntc_normalized"], rr.loc["recovered", "ntc_normalized"], "lower", kind="num", digits=4)},
    ])

ui.section(st, "Sensitivity", "How the trade-off moves with the cost ratio", f"Shelf life {ui.days(shelf)}. Raw policy in slate, recovered policy in teal.")
ui.legend(st)
t = runs[(runs.regime == regime) & (runs.window_name == window) & (runs.intensity == inten) & (runs.lead_time == lead) & (runs.shelf_life == shelf)]
cols = st.columns(3, gap="medium")
for col, metric, title, f in ((cols[0], "fill_rate", "Fill rate", ".0%"), (cols[1], "lost_sales_rate", "Lost-sales rate", ".0%"),
                              (cols[2], "spoilage_rate", "Spoilage rate", ".2%")):
    fig = go.Figure()
    for p in ("raw", "recovered"):
        d = t[t.pipeline == p].sort_values("cost_ratio")
        fig.add_scatter(x=[f"{x:g}" for x in d.cost_ratio], y=d[metric], name=ui.PIPE_LABEL[p], mode="lines+markers", line=dict(color=ui.PIPE_COLOR[p], width=2.4), showlegend=False)
    fig.update_yaxes(tickformat=f)
    fig.update_xaxes(title="Cu/Co")
    ui.chart(col, ui.style_fig(fig, title, 290, legend_top=False))

if regime == "A":
    ui.section(st, "Censoring intensity", "Does recovery matter more when the history is more censored?")
    a = sv[(sv.regime == "A") & (sv.lead_time == lead) & (sv.shelf_life == shelf)]
    shade = {"NONE": "#94A3B8", "LOW": "#5EEAD4", "MEDIUM": "#14B8A6", "HIGH": "#0F766E"}
    fig = go.Figure()
    for k in ["NONE", "LOW", "MEDIUM", "HIGH"]:
        d = a[a.intensity == k].sort_values("cost_ratio")
        if len(d):
            fig.add_scatter(x=[f"{x:g}" for x in d.cost_ratio], y=d.rev, name=k.title(), mode="lines+markers", line=dict(color=shade[k], width=2.6),
                            error_y=dict(type="data", symmetric=False, array=d.rev_ci_high - d.rev, arrayminus=d.rev - d.rev_ci_low, thickness=1, width=4))
    fig.add_hline(y=0, line=dict(color=ui.C["neg"], dash="dot", width=1))
    fig.update_yaxes(tickformat=".0%", title="REV")
    fig.update_xaxes(title="Cu/Co")
    means = a.groupby("intensity").rev.mean()
    title = ("The more censored the history, the more value recovery creates" if {"NONE", "HIGH"} <= set(means.index) and means["HIGH"] > means["NONE"]
             else "Recovery value by censoring intensity")
    ui.chart(st, ui.style_fig(fig, title, 360))

with st.expander("Exact values for every condition in view"):
    show = g[["cost_ratio", "critical_ratio", "shelf_life", "rev", "rev_ci_low", "rev_ci_high", "share_series_rev_positive",
              "share_decisions_material_order_change", "delta_lost", "delta_spoilage"]].sort_values(["shelf_life", "cost_ratio"])
    show.columns = ["Cu/Co", "Critical ratio", "Shelf life", "REV", "CI low", "CI high", "Store-SKUs REV>0", "Orders changed", "Δ lost sales", "Δ spoilage"]
    st.dataframe(show, hide_index=True, width="stretch", column_config={
        **{k: st.column_config.NumberColumn(format="percent") for k in ("REV", "CI low", "CI high", "Store-SKUs REV>0", "Orders changed")},
        "Critical ratio": st.column_config.NumberColumn(format="%.3f"), "Δ lost sales": st.column_config.NumberColumn(format="%.1f"),
        "Δ spoilage": st.column_config.NumberColumn(format="%.1f")})

unc = g[(g.rev_ci_low <= 0) & (g.rev_ci_high >= 0)]
ui.story(st,
         insight=f"In this view, {counts['ci_pos']} of {counts['n']} conditions show significantly lower cost with recovered demand, {counts['ci_zero']} are "
                 f"uncertain and {counts['ci_neg']} are significantly worse.",
         evidence=(f"Uncertain conditions: {', '.join(f'Cu/Co {r:g} · {s} d' for r, s in zip(unc.cost_ratio, unc.shelf_life))}." if len(unc)
                   else "Every condition in view has a confidence interval that excludes zero."),
         why="Recovered demand raises orders. Whether that pays depends on the price of a lost sale relative to waste.",
         implication="Adopt recovered-demand replenishment where the cell is ▲. Where it is ●, the operational case is not established.")
ui.next_step(st, "views/07_where_to_act.py", "Next: 07  Where Should We Act? Prioritise store-SKUs")
