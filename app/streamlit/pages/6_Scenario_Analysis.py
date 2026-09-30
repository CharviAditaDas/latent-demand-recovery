import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import ECON_LABEL, backend_badge, fmt_pct, insight, page_setup  # noqa: E402

page_setup(st, "Scenario Analysis", ":material/tune:")
repo = Repository()
backend_badge(st, repo)
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
runs = repo.table("simulation_runs").merge(repo.table("scenarios"), on="scenario_id")

c = st.columns(4)
regime = c[0].radio("Regime", ["B", "A"], horizontal=True,
                    help="B: reconstructed-demand counterfactual. A: known demand with artificial censoring of the forecast history.")
window = c[1].radio("Window", ["external", "internal"] if regime == "B" else ["internal"], horizontal=True)
intensity = c[2].radio("Censoring intensity", ["NONE"] if regime == "B" else ["NONE", "LOW", "MEDIUM", "HIGH"], horizontal=True)
lead = c[3].radio("Lead time", [1, 2], horizontal=True)
g = sv[(sv.regime == regime) & (sv.window_name == window) & (sv.intensity == intensity) & (sv.lead_time == lead)]
hm = g.pivot_table(index="shelf_life", columns="cost_ratio", values="rev")
st.plotly_chart(px.imshow(hm, text_auto=".1%", color_continuous_scale="RdBu", color_continuous_midpoint=0, aspect="auto",
                          labels=dict(x="Cu/Co", y="shelf life (days)", color="REV"), title="Recovery value (REV) by cost ratio and shelf life"),
                use_container_width=True)
st.caption("REV = (NTC_raw − NTC_recovered) / NTC_raw. Positive: the recovered policy lowers normalized mismatch cost. " + ECON_LABEL)
st.dataframe(g[["cost_ratio", "critical_ratio", "shelf_life", "rev", "rev_ci_low", "rev_ci_high", "share_series_rev_positive",
                "share_decisions_material_order_change", "delta_lost", "delta_spoilage"]].sort_values(["shelf_life", "cost_ratio"]).round(4),
             hide_index=True, use_container_width=True)
shelf = st.select_slider("Shelf life for the trade-off view", options=[1, 3, 5, 7], value=3)
r = runs[(runs.regime == regime) & (runs.window_name == window) & (runs.intensity == intensity) & (runs.lead_time == lead) & (runs.shelf_life == shelf)]
m = r.melt(id_vars=["cost_ratio", "pipeline"], value_vars=["fill_rate", "spoilage_rate", "lost_sales_rate"])
st.plotly_chart(px.line(m, x="cost_ratio", y="value", color="pipeline", facet_col="variable", markers=True, log_x=True, height=330),
                use_container_width=True)
if regime == "A":
    a = sv[(sv.regime == "A") & (sv.lead_time == lead) & (sv.shelf_life == shelf)]
    st.plotly_chart(px.line(a, x="cost_ratio", y="rev", color="intensity", markers=True, log_x=True,
                            title="Regime A: REV by censoring intensity of the forecast history"), use_container_width=True)
best = g.loc[g.rev.idxmax()]
worst = g.loc[g.rev.idxmin()]
insight(
    st,
    what=f"REV ranges from {fmt_pct(worst.rev, signed=True)} (Cu/Co {worst.cost_ratio}, S {worst.shelf_life}) to {fmt_pct(best.rev, signed=True)} "
         f"(Cu/Co {best.cost_ratio}, S {best.shelf_life}).",
    why="Recovered demand raises orders. The gain in availability is worth more when lost sales are expensive and shelf life is long.",
    business="The value of demand recovery depends on the cost structure and perishability; it is not uniform.",
    decision="Adopt recovered-demand replenishment in the scenario cells where REV is positive and its CI excludes zero.",
)
