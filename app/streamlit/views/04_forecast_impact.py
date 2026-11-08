import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import fmt_num, fmt_pct  # noqa: E402

repo = Repository()
fr = repo.table("forecast_runs")
ss = repo.table("store_skus")
SEG = {"external": "External holdout (7 unseen days)", "internal_test": "Internal test (20 days)", "validation": "Validation (14 days)"}

ui.page_header(st, "Story", "04", "Forecast Impact", "Does recovered demand improve the forecast?",
               "Two identical LightGBM pipelines forecast seven days ahead. One learns from recorded sales, the other from recovered demand. "
               "They are scored only on days without a stockout, where the true demand is known.")
seg = st.segmented_control("Evaluation period", list(SEG), format_func=SEG.get, default="external", key="fc_seg") or "external"
o = fr[(fr.segment == seg) & (fr.breakdown == "overall") & fr.horizon.isna()].set_index("pipeline")
if not {"raw", "recovered"} <= set(o.index):
    ui.empty_state(st, "No forecast result for this period")
    st.stop()
r, c = o.loc["raw"], o.loc["recovered"]
ui.legend(st)
ui.compares(st, [
    {"label": "Forecast bias", "raw": fmt_pct(r.wpe, signed=True), "rec": fmt_pct(c.wpe, signed=True), "term": "WPE",
     "chip": ui.delta_chip(r.wpe, c.wpe, "closer0"), "meaning": "Negative = systematic under-forecasting, the error that drives under-ordering."},
    {"label": "Forecast error", "raw": fmt_pct(r.wape), "rec": fmt_pct(c.wape), "term": "WAPE",
     "chip": ui.delta_chip(r.wape, c.wape, "lower"), "meaning": "Overall size of errors on stockout-free target days."},
    {"label": "Mean absolute error", "raw": fmt_num(r.mae, 3), "rec": fmt_num(c.mae, 3), "chip": ui.delta_chip(r.mae, c.mae, "lower", kind="num", digits=3),
     "meaning": "Average daily miss, in normalized units."},
    {"label": "Target-days scored", "raw": f"{int(r.n_scored):,}", "rec": f"{int(c.n_scored):,}", "meaning": "Identical evaluation mask for both pipelines."},
])

h = fr[(fr.segment == seg) & (fr.breakdown == "overall") & fr.horizon.notna()].copy()
h["horizon"] = h.horizon.astype(int)
hr, hc = h[h.pipeline == "raw"].sort_values("horizon"), h[h.pipeline == "recovered"].sort_values("horizon")
under_all = bool((hr.wpe < 0).all()) if len(hr) else False
t_bias = (f"Raw forecasts under-predict at all 7 horizons; recovered bias stays within ±{hc.wpe.abs().max() * 100:.1f}%" if under_all and len(hc)
          else "How does forecast bias behave across the 7-day horizon?")
better_h = int((hc.wape.values < hr.wape.values).sum()) if len(hr) == len(hc) else 0
t_err = f"Recovered demand lowers forecast error at {better_h} of {len(hc)} horizons" if len(hc) else "Forecast error across the horizon"
cl, cr = st.columns(2, gap="large")
for col, metric, title, fmt in ((cl, "wpe", t_bias, ".0%"), (cr, "wape", t_err, ".0%")):
    fig = go.Figure()
    for p, d in (("raw", hr), ("recovered", hc)):
        fig.add_scatter(x=[f"T+{x}" for x in d.horizon], y=d[metric], name=ui.PIPE_LABEL[p], mode="lines+markers",
                        line=dict(color=ui.PIPE_COLOR[p], width=2.6), marker=dict(size=8))
    if metric == "wpe":
        fig.add_hline(y=0, line=dict(color=ui.C["muted"], dash="dot", width=1))
    fig.update_yaxes(tickformat=fmt, title="bias (WPE)" if metric == "wpe" else "error (WAPE)")
    ui.chart(col, ui.style_fig(fig, title, 340))

ui.section(st, "Forecast divergence", "Where do the two signals disagree enough to matter?",
           f"A divergence is {ui.tip('Forecast divergence', 'material')} if the recovered forecast differs from the raw one by ≥ 10% or ≥ 1 normalized unit.")
ds = repo.forecast_divergence_summary()
if len(ds):
    o89 = ds[ds.origin_day == ds.origin_day.max()].sort_values("horizon")
    fig = go.Figure()
    for od, color, nm in ((ds.origin_day.min(), ui.C["raw_soft"], "Internal-test origin"), (ds.origin_day.max(), ui.C["rec"], "External-holdout origin")):
        g = ds[ds.origin_day == od].sort_values("horizon")
        fig.add_bar(x=[f"T+{x}" for x in g.horizon], y=g.share_material, name=f"{nm} (day {od})", marker_color=color)
    fig.update_layout(barmode="group")
    fig.update_yaxes(tickformat=".0%", title="store-SKUs with material divergence")
    ui.chart(st, ui.style_fig(fig, f"{o89.share_material.iloc[0]:.0%} of store-SKUs get a materially different next-day forecast; recovered is higher on average",
                                 330) if len(o89) and o89.mean_signed.iloc[0] > 0 else ui.style_fig(fig, "Share of store-SKUs with a material forecast change", 330))

ui.section(st, "Store-SKU view", "What does the 7-day forecast look like for one item?")
store, prod, row = ui.series_selector(st, ss, key="fc")
f = repo.forecast_series(store, prod)
origins = sorted(int(x) for x in f.origin_day.unique()) if len(f) else []
if not origins:
    ui.empty_state(st, "Forecast data is unavailable for this store-SKU")
else:
    od = st.segmented_control("Forecast made at", origins, default=origins[-1], key="fc_origin",
                              format_func=lambda x: f"day {x} ({'external holdout' if x == origins[-1] else 'internal test'})") or origins[-1]
    g = f[f.origin_day == od].sort_values("horizon")
    x = [f"T+{v}" for v in g.horizon]
    fig = go.Figure()
    for p, fill in (("raw", "rgba(100,116,139,.14)"), ("recovered", "rgba(15,118,110,.14)")):
        fig.add_scatter(x=x, y=g[f"{p}_q90"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=x, y=g[f"{p}_q10"], fill="tonexty", fillcolor=fill, mode="lines", line=dict(width=0), name=f"{ui.PIPE_LABEL[p]}: 80% range")
        fig.add_scatter(x=x, y=g[f"{p}_q50"], name=f"{ui.PIPE_LABEL[p]}: median", line=dict(color=ui.PIPE_COLOR[p], width=2.8), mode="lines+markers")
    ob = g[g.target_observable.astype(bool)]
    fig.add_scatter(x=[f"T+{v}" for v in ob.horizon], y=ob.target_observed, mode="markers", name="Actual demand (stockout-free days)",
                    marker=dict(color=ui.C["text"], size=9, symbol="circle-open", line=dict(width=2)))
    fig.update_yaxes(title="daily demand (normalized)")
    mat = int(g.material_divergence.astype(bool).sum())
    ui.chart(st, ui.style_fig(fig, f"Store {store} · SKU {prod}: forecasts diverge materially on {mat} of 7 days", 380))

with st.expander("Largest material divergences at the external-holdout origin"):
    md = repo.material_divergences(89, 100)
    if len(md):
        show = md[["store_id", "product_id", "horizon", "raw_q50", "recovered_q50", "abs_divergence", "rel_divergence"]].rename(columns={
            "store_id": "Store", "product_id": "SKU", "horizon": "Horizon", "raw_q50": "Raw forecast", "recovered_q50": "Recovered forecast",
            "abs_divergence": "Difference", "rel_divergence": "Relative difference"})
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            "Raw forecast": st.column_config.NumberColumn(format="%.2f"), "Recovered forecast": st.column_config.NumberColumn(format="%.2f"),
            "Difference": st.column_config.NumberColumn(format="%.2f"), "Relative difference": st.column_config.NumberColumn(format="percent")})
    else:
        ui.empty_state(st, "No material divergences found")

with st.expander("Accuracy by volume tier and stockout intensity"):
    b = fr[(fr.segment == seg) & (fr.breakdown != "overall")]
    if len(b):
        t = b.pivot_table(index=["breakdown", "breakdown_level"], columns="pipeline", values=["wape", "wpe"]).reset_index()
        t.columns = ["Breakdown", "Level", "WAPE raw", "WAPE recovered", "WPE raw", "WPE recovered"]
        t["Breakdown"] = t.Breakdown.map({"by_volume_tier": "Volume tier", "by_stockout_tier": "Stockout intensity"})
        st.dataframe(t, hide_index=True, width="stretch", column_config={k: st.column_config.NumberColumn(format="percent") for k in t.columns[2:]})

reduced = abs(c.wpe) < abs(r.wpe)
if r.wpe < 0 and reduced and abs(c.wpe) <= abs(r.wpe) / 2:
    bias_txt = "removes most of the systematic under-forecast"
elif r.wpe < 0 and reduced:
    bias_txt = "reduces the systematic under-forecast" + (" but tips into over-forecasting" if c.wpe > 0 else "")
elif c.wpe > 0 and abs(c.wpe) > abs(r.wpe):
    bias_txt = "over-forecasts in this period, so absolute bias increases"
else:
    bias_txt = "does not reduce forecast bias in this period"
dw = c.wape - r.wape
ui.story(st,
         insight=f"Recovered demand {bias_txt} "
                 f"({fmt_pct(r.wpe, signed=True)} → {fmt_pct(c.wpe, signed=True)}), while overall error is "
                 f"{'essentially unchanged' if abs(dw) <= .005 else ('lower' if dw < 0 else 'slightly higher')} ({fmt_pct(r.wape)} → {fmt_pct(c.wape)}).",
         evidence="Identical models, features, seeds and origins; only stockout-free target days are scored.",
         why="Better forecast accuracy is evidence of signal improvement, but it does not by itself create business value. Value appears only if orders and inventory outcomes change.",
         implication="Judge recovery on decisions and outcomes, not on accuracy alone. Next: does the order change?")
ui.next_step(st, "views/05_decision_and_value.py", "Next: 05  Decision & Value. Do orders and outcomes change?")
