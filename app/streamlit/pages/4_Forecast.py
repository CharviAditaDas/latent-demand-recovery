import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import backend_badge, fmt_pct, insight, kpi, page_setup, select_series  # noqa: E402

page_setup(st, "Forecast", ":material/trending_up:")
repo = Repository()
backend_badge(st, repo)
fr = repo.table("forecast_runs")
ss = repo.table("store_skus")

seg = st.radio("Evaluation segment", ["internal_test", "external", "validation"], horizontal=True)
o = fr[(fr.segment == seg) & (fr.breakdown == "overall") & fr.horizon.isna()].set_index("pipeline")
c = st.columns(4)
kpi(c[0], "WAPE raw", fmt_pct(o.loc["raw", "wape"]), "Error of the forecast trained on censored sales.")
kpi(c[1], "WAPE recovered", fmt_pct(o.loc["recovered", "wape"]), "The same model, features and origins, trained on recovered demand.")
kpi(c[2], "Bias (WPE) raw", fmt_pct(o.loc["raw", "wpe"], signed=True), "Negative = the raw pipeline under-forecasts true demand.")
kpi(c[3], "Bias (WPE) recovered", fmt_pct(o.loc["recovered", "wpe"], signed=True), "Scored only on target days without a daytime stockout.")
h = fr[(fr.segment == seg) & (fr.breakdown == "overall") & fr.horizon.notna()]
cc = st.columns(2)
cc[0].plotly_chart(px.line(h, x="horizon", y="wape", color="pipeline", markers=True, title="WAPE by horizon (T+1…T+7)"), use_container_width=True)
cc[1].plotly_chart(px.line(h, x="horizon", y="wpe", color="pipeline", markers=True, title="Bias (WPE) by horizon"), use_container_width=True)
b = fr[(fr.segment == seg) & (fr.breakdown != "overall")]
st.dataframe(b.pivot_table(index=["breakdown", "breakdown_level"], columns="pipeline", values=["wape", "wpe"]).round(4), use_container_width=True)

st.subheader("7-day forecast for one store-SKU")
store, prod, row = select_series(st, ss)
f = repo.forecast_series(store, prod)
origin = st.radio("Forecast origin", [82, 89], horizontal=True, format_func=lambda d: f"day {d} ({'internal test' if d == 82 else 'external holdout'})")
g = f[f.origin_day == origin]
fig = go.Figure()
for p, col in (("raw", "#888888"), ("recovered", "#1f77b4")):
    fig.add_trace(go.Scatter(x=g.target_day, y=g[f"{p}_q90"], line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=g.target_day, y=g[f"{p}_q10"], fill="tonexty", line=dict(width=0), opacity=0.3, name=f"{p} q10-q90"))
    fig.add_trace(go.Scatter(x=g.target_day, y=g[f"{p}_q50"], name=f"{p} median", line=dict(color=col)))
obs = g[g.target_observable]
fig.add_trace(go.Scatter(x=obs.target_day, y=obs.target_observed, mode="markers", name="observed demand (stockout-free days)", marker=dict(color="black")))
fig.update_layout(height=400, xaxis_title="target day", yaxis_title="daily demand (normalized)")
st.plotly_chart(fig, use_container_width=True)
st.dataframe(g[["horizon", "raw_q50", "recovered_q50", "abs_divergence", "rel_divergence", "material_divergence"]].round(3), hide_index=True, use_container_width=True)

st.subheader("Where raw and recovered forecasts materially diverge")
ds = repo.forecast_divergence_summary()
st.plotly_chart(px.bar(ds, x="horizon", y="share_material", color=ds.origin_day.astype(str), barmode="group",
                       title="Share of store-SKUs with material divergence (>=10% or >=1 unit)"), use_container_width=True)
st.dataframe(repo.material_divergences(89, 100)[["store_id", "product_id", "horizon", "raw_q50", "recovered_q50", "abs_divergence", "rel_divergence"]].round(3),
             hide_index=True, use_container_width=True)
insight(
    st,
    what=f"On the {seg.replace('_', ' ')} segment, forecast bias moves from {fmt_pct(o.loc['raw', 'wpe'], signed=True)} to {fmt_pct(o.loc['recovered', 'wpe'], signed=True)}.",
    why="Censored history teaches the raw model that demand is lower than it is.",
    business="Material divergences mark store-SKUs where the choice of demand signal would change the plan.",
    decision="Review orders first where forecasts diverge materially; the Inventory Decision page shows the effect on the order.",
)
