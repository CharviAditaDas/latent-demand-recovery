import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui, whatif  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import fmt_num, fmt_pct  # noqa: E402
from ldr.forecasting.divergence import material_change  # noqa: E402
from ldr.inventory.policy import COST_RATIOS, critical_ratio, quantile_name  # noqa: E402

repo = Repository()
meta = repo.metadata()
R = research_reports()
ss = repo.table("store_skus")
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
runs = repo.table("simulation_runs").merge(repo.table("scenarios"), on="scenario_id")
qe = repo.table("quantile_eval")
L = int(meta.get("primary_lead_time", 1))
QCOL = {"Q20": "q20", "Q33.3": "q33", "Q50": "q50", "Q66.7": "q67", "Q80": "q80"}
VERDICT_TONE = {"recovered lower cost": "pos", "recovered higher cost": "neg", "no clear difference": "warn"}
VERDICT_SYM = {"recovered lower cost": "▲", "recovered higher cost": "▼", "no clear difference": "●"}
REGIMES = {"B · external holdout": ("B", "external", "NONE"), "B · internal test": ("B", "internal", "NONE"),
           "A · known demand (no added censoring)": ("A", "internal", "NONE")}

ui.page_header(st, "Evidence", "11", "Ordering & Final Results", "What was ordered each day, what did it cost, and under which conditions?",
               "The rolling Newsvendor policy places a new order every day from the next-day forecast at the quantile set by the cost ratio. "
               f"Results: simulation {ui.esc(meta.get('simulation_version', ''))}, decision quantiles {ui.esc(meta.get('forecast_extension_version', ''))}, "
               f"lead time {L} day, FEFO. {ui.esc(ui.ECON_LABEL)}")

# ------------------------------------------------------------------ 1. mapping
ui.section(st, "Newsvendor rule", "From cost ratio to forecast quantile",
           f"{ui.tip('Critical Ratio')} CR = Cu ÷ (Cu + Co). The order-up-to level is the direct LightGBM forecast at exactly that quantile. "
           "Q50 is the existing median forecast; the other four are separate quantile models trained with the same framework.")
st.dataframe(pd.DataFrame({"Cu / Co": list(COST_RATIOS), "Critical ratio": [critical_ratio(r) for r in COST_RATIOS],
                           "Forecast quantile": [quantile_name(r) for r in COST_RATIOS]}),
             hide_index=True, width="stretch", column_config={"Critical ratio": st.column_config.NumberColumn(format="%.4f")})

# ------------------------------------------------------------------ 2. ordering decision
ui.section(st, "Ordering decision", "The daily order for one store-SKU",
           "Each row is one decision taken at the end of a day with the information available that day: the T+1 forecast at the selected quantile, "
           f"the {ui.tip('Inventory position', 'inventory position')} and the resulting order, order = max(0, forecast − inventory position).")
with st.container(border=True):
    store, prod, row = ui.series_selector(st, ss, key="or")
    a, b, c = st.columns(3)
    ratio = a.select_slider("Lost-sale cost vs spoilage cost (Cu/Co)", list(COST_RATIOS), value=1.0, key="or_ratio")
    shelf = b.select_slider("Shelf life (days, scenario)", [1, 3, 5, 7], value=3, key="or_shelf")
    window = c.segmented_control("Evaluation window", ["external", "internal"], default="external", key="or_win",
                                 format_func=lambda w: "External holdout" if w == "external" else "Internal test") or "external"
wi = repo.whatif_series(store, prod)
if not whatif.covers(wi, window):
    ui.empty_state(st, "Ordering inputs are unavailable for this store-SKU")
else:
    led = {p: whatif.ordering_ledger(wi, p, ratio, shelf, window) for p in ("raw", "recovered")}
    d0 = pd.Timestamp(meta["date0"]) if meta.get("date0") else None
    fig = go.Figure()
    for p, dash, sym in (("raw", "dash", "circle"), ("recovered", "solid", "diamond")):
        fig.add_scatter(x=led[p].decision_day, y=led[p].recommended_order, name=f"Order · {ui.PIPE_LABEL[p]}", mode="lines+markers",
                        line=dict(color=ui.PIPE_COLOR[p], width=2, dash=dash), marker=dict(size=8, symbol=sym),
                        hovertemplate="decision day %{x}<br>order %{y:.2f}<extra>" + ui.PIPE_LABEL[p] + "</extra>")
    fig.add_scatter(x=led["raw"].decision_day, y=led["raw"].demand_next_day, name="Demand on the delivery day", mode="lines",
                    line=dict(color=ui.C["text"], width=1.5, dash="dot"), hovertemplate="demand next day %{y:.2f}<extra></extra>")
    w0 = whatif.WINDOWS[window][0]
    fig.add_vrect(x0=w0 - .5, x1=w0 + 5.5, fillcolor="#F1F5F9", opacity=.9, line_width=0, layer="below", annotation_text="warm-up deliveries (not scored)",
                  annotation_position="top left", annotation_font_size=10)
    fig.update_xaxes(title="decision day (order arrives the next morning)", dtick=1)
    fig.update_yaxes(title="units (normalized)", rangemode="tozero")
    n_mat = int(material_change(led["raw"].recommended_order.to_numpy(), led["recovered"].recommended_order.to_numpy()).sum())
    ui.chart(st, ui.style_fig(fig, f"{quantile_name(ratio)} orders at Cu/Co {ratio:g}: the two signals differ materially on {n_mat} of {len(led['raw'])} decisions", 360))
    ui.compares(st, [
        {"label": "Mean daily order", "raw": fmt_num(led["raw"].recommended_order.mean(), 3), "rec": fmt_num(led["recovered"].recommended_order.mean(), 3),
         "chip": ui.delta_chip(led["raw"].recommended_order.mean(), led["recovered"].recommended_order.mean(), None, kind="num", digits=3)},
        {"label": f"Mean {quantile_name(ratio)} forecast (T+1)", "raw": fmt_num(led["raw"].forecast_value.mean(), 3),
         "rec": fmt_num(led["recovered"].forecast_value.mean(), 3),
         "chip": ui.delta_chip(led["raw"].forecast_value.mean(), led["recovered"].forecast_value.mean(), None, kind="num", digits=3)},
        {"label": "Mean inventory position", "raw": fmt_num(led["raw"].inventory_position.mean(), 3), "rec": fmt_num(led["recovered"].inventory_position.mean(), 3),
         "chip": ui.delta_chip(led["raw"].inventory_position.mean(), led["recovered"].inventory_position.mean(), None, kind="num", digits=3)},
    ])
    tbl = pd.concat([led[p] for p in ("raw", "recovered")]).sort_values(["decision_day", "pipeline"])
    tbl.insert(0, "store_id", store)
    tbl.insert(1, "product_id", prod)
    if d0 is not None:
        tbl.insert(3, "decision_date", [(d0 + pd.Timedelta(days=int(x))).date() for x in tbl.decision_day])
    tbl["shelf_life"] = shelf
    show = tbl.drop(columns=["delivery_day", "sales_next_day", "lost_next_day", "spoilage_next_day", "scored_next_day", "demand_next_day"])
    st.dataframe(show.round(4), hide_index=True, width="stretch", height=330, column_config={
        "horizon": st.column_config.NumberColumn("horizon (T+)"), "critical_ratio": st.column_config.NumberColumn(format="%.4f"),
        "forecast_value": st.column_config.NumberColumn("forecast value (order-up-to)"), "recommended_order": st.column_config.NumberColumn("recommended order")})
    st.download_button("Download this ordering ledger (CSV)", tbl.to_csv(index=False).encode(), f"ordering_{store}_{prod}_{window}_R{ratio:g}_S{shelf}.csv",
                       "text/csv", key="or_dl", icon=":material/download:")

    dq = repo.decision_quantile_series(store, prod)
    if len(dq):
        origin = 89 if window == "external" else 82
        g = dq[dq.origin_day == origin].sort_values("horizon")
        cols = st.columns(2, gap="medium")
        top = 1.08 * max(float(g[f"{p}_q80"].max()) for p in ("raw", "recovered")) or 1.0  # same scale in both panels
        for col, p in zip(cols, ("raw", "recovered")):
            fig = go.Figure()
            for name, key in QCOL.items():
                sel = name == quantile_name(ratio)
                fig.add_scatter(x=[f"T+{h}" for h in g.horizon], y=g[f"{p}_{key}"], name=name, mode="lines+markers" if sel else "lines",
                                line=dict(color=ui.PIPE_COLOR[p], width=3 if sel else 1.3, dash="solid" if sel else "dot"),
                                opacity=1.0 if sel else .55, showlegend=False, hovertemplate=name + " %{y:.2f}<extra>%{x}</extra>")
            fig.update_yaxes(title="units (normalized)", range=[0, top])
            ui.chart(col, ui.style_fig(fig, f"{ui.PIPE_LABEL[p]}: decision quantiles from day {origin}, {quantile_name(ratio)} highlighted", 300, legend_top=False))
        ui.render(st, '<div class="ldr-sub">Seven horizons, five decision quantiles (bottom to top: Q20, Q33.3, Q50, Q66.7, Q80), same scale in both panels. '
                      'The policy with a 1-day lead time uses T+1.</div>')

# ------------------------------------------------------------------ 3. business value
ui.section(st, "Business value", "Raw vs recovered under the selected conditions",
           f"{ui.tip('NTC', 'Normalized Total Cost')} is the primary metric. The other metrics explain it: recovered demand changes orders, which trades lost sales against spoilage.")
rname = st.segmented_control("Demand regime", list(REGIMES), default=list(REGIMES)[0], key="or_regime") or list(REGIMES)[0]
regime, rwin, inten = REGIMES[rname]
if regime == "B":
    ui.callout(st, f"<b>{ui.tip('Regime B')}, the main natural-stockout experiment.</b> Both policies face the same demand: recorded sales on stockout-free days and "
                   "recovered demand on stockout days. That demand is reconstructed, not ground truth, and on stockout days it is the signal the recovered policy "
                   "was trained on, so these values lean in favour of recovery.", "warn")
else:
    ui.callout(st, f"<b>{ui.tip('Regime A')}, the known-demand reference.</b> Only store-SKUs whose test days were all stockout-free are used, so demand is known on "
                   "every simulated day. It is a reference experiment on a small subset with no stockout in the test window, not proof about natural stockouts.", "info")
g = sv[(sv.regime == regime) & (sv.window_name == rwin) & (sv.intensity == inten) & (sv.lead_time == L)]
cell = g[(g.cost_ratio == ratio) & (g.shelf_life == shelf)]
rr = runs[runs.scenario_id.isin(cell.scenario_id)].set_index("pipeline")
if not len(cell) or not {"raw", "recovered"} <= set(rr.index):
    ui.empty_state(st, "No result exists for this combination")
else:
    cell = cell.iloc[0]
    tone = VERDICT_TONE.get(cell.verdict, "neutral")
    ui.render(st, f"""<div class="ldr-card" style="display:flex;flex-wrap:wrap;gap:24px;align-items:center;justify-content:space-between">
    <div><div class="ldr-crumb">ΔNTC% {ui.info('ΔNTC%')}</div><div style="font-size:2.2rem;font-weight:800;color:{ui.TONES[tone]};letter-spacing:-.02em">
    {cell.delta_ntc_pct:+.1f}%</div><div class="ldr-sub">95% CI {cell.delta_ntc_pct_ci_low:+.1f}% to {cell.delta_ntc_pct_ci_high:+.1f}% · {ui.badge(cell.verdict, tone)}</div></div>
    <div style="max-width:560px" class="ldr-sub">NTC {fmt_num(rr.loc['raw', 'ntc_normalized'], 4)} (raw) → {fmt_num(rr.loc['recovered', 'ntc_normalized'], 4)} (recovered) per unit of demand,
    Cu/Co {ratio:g}, shelf life {shelf} d, {int(cell.n_series):,} store-SKUs. Paired bootstrap over store-SKU series, {int(cell.n_boot):,} replicates.
    {ui.esc(ui.ECON_LABEL)}</div></div>""")
    ui.compares(st, [
        {"label": "Lost-sales rate", "raw": fmt_pct(rr.loc["raw", "lost_sales_rate"]), "rec": fmt_pct(rr.loc["recovered", "lost_sales_rate"]),
         "chip": ui.delta_chip(rr.loc["raw", "lost_sales_rate"], rr.loc["recovered", "lost_sales_rate"], "lower"), "meaning": "Unmet demand ÷ demand."},
        {"label": "Fill rate", "raw": fmt_pct(rr.loc["raw", "fill_rate"]), "rec": fmt_pct(rr.loc["recovered", "fill_rate"]), "term": "Fill rate",
         "chip": ui.delta_chip(rr.loc["raw", "fill_rate"], rr.loc["recovered", "fill_rate"], "higher")},
        {"label": "Spoilage ÷ demand", "raw": fmt_pct(rr.loc["raw", "spoilage_per_demand"], 2), "rec": fmt_pct(rr.loc["recovered", "spoilage_per_demand"], 2),
         "chip": ui.delta_chip(rr.loc["raw", "spoilage_per_demand"], rr.loc["recovered", "spoilage_per_demand"], "lower", digits=2),
         "meaning": f"Per received unit: {fmt_pct(rr.loc['raw', 'spoilage_rate'], 2)} → {fmt_pct(rr.loc['recovered', 'spoilage_rate'], 2)}."},
        {"label": "Average inventory exposure", "raw": fmt_num(rr.loc["raw", "inventory_exposure"], 3), "rec": fmt_num(rr.loc["recovered", "inventory_exposure"], 3),
         "chip": ui.delta_chip(rr.loc["raw", "inventory_exposure"], rr.loc["recovered", "inventory_exposure"], "lower", kind="num", digits=3),
         "meaning": "Mean end-of-day stock per store-SKU."},
        {"label": "Mean daily order", "raw": fmt_num(rr.loc["raw", "mean_daily_order"], 3), "rec": fmt_num(rr.loc["recovered", "mean_daily_order"], 3),
         "chip": f'<span class="ldr-chip c-rec">{cell.rel_total_order_diff * 100:+.1f}% total order volume</span>', "term": "Order divergence",
         "meaning": f"{fmt_pct(cell.share_decisions_material_order_change)} of daily orders differ materially; mean absolute difference "
                    f"{fmt_num(cell.mean_abs_order_diff, 3)} units."},
        {"label": "Normalized Total Cost", "raw": fmt_num(rr.loc["raw", "ntc_normalized"], 4), "rec": fmt_num(rr.loc["recovered", "ntc_normalized"], 4), "term": "NTC",
         "chip": ui.delta_chip(rr.loc["raw", "ntc_normalized"], rr.loc["recovered", "ntc_normalized"], "lower", kind="num", digits=4)},
    ])

# ------------------------------------------------------------------ 4. sensitivity
ui.section(st, "Sensitivity analysis", "ΔNTC% across every cost ratio and shelf life",
           "Positive values mean the recovered-demand policy has the lower Normalized Total Cost. The symbol comes only from the 95% bootstrap interval.")
cols = st.columns(len(REGIMES), gap="medium")
summary = []
prim = sv[(sv.lead_time == L) & (sv.intensity == "NONE")]
m = float(prim.delta_ntc_pct.abs().max()) if len(prim) else 1.0  # one colour scale for the three panels
SHORT = {"B · external holdout": "B · external", "B · internal test": "B · internal", "A · known demand (no added censoring)": "A · known demand"}
for col, (name, (rg, wn, it)) in zip(cols, REGIMES.items()):
    gg = sv[(sv.regime == rg) & (sv.window_name == wn) & (sv.intensity == it) & (sv.lead_time == L)]
    if not len(gg):
        ui.empty_state(col, "No result for this regime")
        continue
    ratios, shelves = sorted(gg.cost_ratio.unique()), sorted(gg.shelf_life.unique())
    z, txt, hov = [], [], []
    for s in shelves:
        zr, tr, hr = [], [], []
        for r in ratios:
            x = gg[(gg.shelf_life == s) & (gg.cost_ratio == r)]
            if len(x):
                x = x.iloc[0]
                zr.append(x.delta_ntc_pct)
                tr.append(f"<b>{x.delta_ntc_pct:+.1f}%</b><br>{VERDICT_SYM.get(x.verdict, '')}")
                hr.append(f"Cu/Co {r:g} · shelf life {s} d<br>ΔNTC% {x.delta_ntc_pct:+.1f}% (95% CI {x.delta_ntc_pct_ci_low:+.1f}% to {x.delta_ntc_pct_ci_high:+.1f}%)<br>{x.verdict}")
            else:
                zr.append(None)
                tr.append("")
                hr.append("")
        z.append(zr)
        txt.append(tr)
        hov.append(hr)
    fig = go.Figure(go.Heatmap(z=z, x=[f"{r:g}" for r in ratios], y=[f"{s} d" for s in shelves], text=txt, texttemplate="%{text}", customdata=hov,
                               hovertemplate="%{customdata}<extra></extra>", zmin=-m, zmax=m, showscale=False, xgap=2, ygap=2, textfont=dict(size=10),
                               colorscale=[[0, "#DC2626"], [0.5, "#FFFFFF"], [1, "#059669"]]))
    fig.update_xaxes(title="Cu/Co")
    fig.update_yaxes(title="Shelf life", autorange="reversed")
    n_pos, n_neg = int((gg.verdict == "recovered lower cost").sum()), int((gg.verdict == "recovered higher cost").sum())
    summary.append((name, len(gg), n_pos, n_neg, len(gg) - n_pos - n_neg, int(gg.n_series.iloc[0])))
    ui.chart(col, ui.style_fig(fig, f"{SHORT[name]}: lower cost in {n_pos} of {len(gg)}", 330, legend_top=False))
ui.render(st, '<div class="ldr-legend"><span>▲ recovered lower cost: 95% CI above zero</span><span>● no clear difference: CI includes zero</span>'
              '<span>▼ recovered higher cost: CI below zero</span></div>')

full = sv[sv.lead_time == L].merge(
    runs[runs.lead_time == L].pivot(index="scenario_id", columns="pipeline",
                                    values=["ntc_normalized", "lost_sales_rate", "fill_rate", "spoilage_rate", "spoilage_per_demand", "inventory_exposure",
                                            "mean_daily_order"]).pipe(lambda d: d.set_axis([f"{a}_{b}" for a, b in d.columns], axis=1)).reset_index(),
    on="scenario_id")
full["quantile"] = [quantile_name(float(r)) for r in full.cost_ratio]
tbl = full[["regime", "window_name", "intensity", "cost_ratio", "quantile", "shelf_life", "n_series", "ntc_normalized_raw", "ntc_normalized_recovered",
            "delta_ntc_pct", "delta_ntc_pct_ci_low", "delta_ntc_pct_ci_high", "verdict", "lost_sales_rate_raw", "lost_sales_rate_recovered", "fill_rate_raw",
            "fill_rate_recovered", "spoilage_per_demand_raw", "spoilage_per_demand_recovered", "spoilage_rate_raw", "spoilage_rate_recovered",
            "inventory_exposure_raw", "inventory_exposure_recovered", "mean_daily_order_raw", "mean_daily_order_recovered",
            "share_decisions_material_order_change", "mean_abs_order_diff", "rel_total_order_diff"]].sort_values(
    ["regime", "window_name", "intensity", "shelf_life", "cost_ratio"], ascending=[False, True, True, True, True])
with st.expander(f"Complete result matrix ({len(tbl)} cells: every regime, cost ratio and shelf life)"):
    st.dataframe(tbl.round(4), hide_index=True, width="stretch", height=420)
    st.download_button("Download the result matrix (CSV)", tbl.to_csv(index=False).encode(), "business_value_grid.csv", "text/csv", key="or_grid_dl",
                       icon=":material/download:")

# ------------------------------------------------------------------ 5. quantile validation
ui.section(st, "Decision-quantile check", "Are the forecast quantiles calibrated?",
           f"{ui.tip('Coverage')} should be close to the quantile level. {ui.tip('Pinball loss')} is the quantile forecast error (lower is better). "
           "These are diagnostics: no model was selected or tuned with them, or with any inventory result.")
c1, c2 = st.columns(2)
tgt = c1.segmented_control("Scored against", ["observed_sales_observable_days", "evaluation_demand_all_days"], default="observed_sales_observable_days", key="or_tgt",
                           format_func=lambda t: "Recorded sales, stockout-free days" if t.startswith("observed") else "Simulation demand, all days") or "observed_sales_observable_days"
seg = c2.segmented_control("Period", ["internal_test", "external", "validation"], default="internal_test", key="or_seg",
                           format_func=lambda s: {"internal_test": "Internal test", "external": "External holdout", "validation": "Validation"}[s]) or "internal_test"
q = qe[(qe.target == tgt) & (qe.segment == seg) & (qe.horizon == 0) & qe.quantile_label.isin(list(QCOL.values()))].sort_values("quantile")
if not len(q):
    ui.empty_state(st, "No quantile evaluation is available for this selection")
else:
    fig = go.Figure()
    fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect calibration", line=dict(color="#94A3B8", width=1, dash="dot"), hoverinfo="skip")
    for p, dash, sym in (("raw", "dash", "circle"), ("recovered", "solid", "diamond")):
        d = q[q.pipeline == p]
        fig.add_scatter(x=d["quantile"], y=d.coverage, name=ui.PIPE_LABEL[p], mode="lines+markers", line=dict(color=ui.PIPE_COLOR[p], width=2, dash=dash),
                        marker=dict(size=9, symbol=sym), customdata=d.quantile_name,
                        hovertemplate="%{customdata}: coverage %{y:.1%} (nominal %{x:.1%})<extra>" + ui.PIPE_LABEL[p] + "</extra>")
    fig.update_xaxes(title="nominal quantile level", tickformat=".0%", range=[0.1, 0.9], tickvals=sorted(q["quantile"].unique()))
    fig.update_yaxes(title="empirical coverage", tickformat=".0%", range=[0, 1])
    gap = q.assign(a=q.coverage_gap.abs()).groupby("pipeline").a.mean()
    title = (f"Mean gap to the nominal level: raw {gap.get('raw', float('nan')) * 100:.1f} pp, recovered {gap.get('recovered', float('nan')) * 100:.1f} pp")
    left, right = st.columns([1.1, 1], gap="large")
    ui.chart(left, ui.style_fig(fig, title, 360))
    pt = q.pivot(index=["quantile_name", "quantile"], columns="pipeline", values=["coverage", "pinball_loss"]).sort_index(level="quantile")
    pt.columns = [f"{ {'coverage': 'Coverage', 'pinball_loss': 'Pinball'}[a]} {'raw' if b == 'raw' else 'rec.'}" for a, b in pt.columns]
    right.dataframe(pt.reset_index().drop(columns="quantile").rename(columns={"quantile_name": "Quantile"}), hide_index=True, width="stretch", column_config={
        **{c: st.column_config.NumberColumn(format="percent") for c in pt.columns if c.startswith("Coverage")},
        **{c: st.column_config.NumberColumn(format="%.4f") for c in pt.columns if c.startswith("Pinball")}})
    if tgt.startswith("observed"):
        ui.callout(right, "Stockout-free days are the only days where demand is truly observed, but they leave out stockout days, whose estimated demand is "
                          "higher on average. A signal centred on full demand therefore looks high against this sample.", "neutral")
    else:
        ui.callout(right, "The simulation demand is reconstructed, and on stockout days it is the recovered signal itself. A raw-sales signal looks low against it "
                          "by construction.", "warn")
    by_h = qe[(qe.target == tgt) & (qe.segment == seg) & (qe.horizon > 0) & qe.quantile_label.isin(list(QCOL.values()))]
    with st.expander("Pinball loss and coverage by horizon (T+1 … T+7)"):
        st.dataframe(by_h[["pipeline", "horizon", "quantile_name", "model_version", "n_scored", "pinball_loss", "coverage", "coverage_gap"]]
                     .sort_values(["pipeline", "horizon", "quantile_name"]).round(4), hide_index=True, width="stretch", height=380)

# ------------------------------------------------------------------ story
b_ext = next((s for s in summary if s[0].startswith("B · external")), None)
a_ref = next((s for s in summary if s[0].startswith("A")), None)
fc = (R.get("forecast", {}).get("external", {}) or {}).get("overall", {})
ev = ""
if b_ext:
    ev = f"Regime B external: recovered lower cost in {b_ext[2]} of {b_ext[1]} cells, higher in {b_ext[3]}, no clear difference in {b_ext[4]}."
if a_ref:
    ev += f" Regime A reference ({a_ref[5]} store-SKUs): lower in {a_ref[2]} of {a_ref[1]}, higher in {a_ref[3]}, no clear difference in {a_ref[4]}."
why = "Recovery re-centres the demand signal; it is not a more accurate forecast."
if fc:
    why = (f"Recovery re-centres the demand signal (external bias {fmt_pct(fc['raw']['wpe'], signed=True)} → {fmt_pct(fc['recovered']['wpe'], signed=True)}) without "
           f"lowering forecast error (WAPE {fmt_pct(fc['raw']['wape'])} → {fmt_pct(fc['recovered']['wape'])}). Any cost difference comes from differently "
           "centred orders, not from a more accurate forecast.")
ui.story(st, insight="Whether recovered demand lowers cost is decided cell by cell, by the confidence interval, never by a single favourable cell.",
         evidence=ev, why=why,
         implication="Read the grid as a whole: consistency across cost ratios and shelf lives, effect size and interval. Results hold for this cohort, period, "
                     "recovery method and simulation design only.")
