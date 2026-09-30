"""Executive Overview: entry point of the decision-support application.

Run locally:  streamlit run app/streamlit/Home.py
Streamlit Community Cloud: main file path = app/streamlit/Home.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st  # noqa: E402

from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import ECON_LABEL, backend_badge, fmt_num, fmt_pct, insight, kpi, page_setup  # noqa: E402

page_setup(st, "Executive Overview", ":material/dashboard:")
repo = Repository()
backend_badge(st, repo)
R = research_reports()
meta = repo.metadata()
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
runs = repo.table("simulation_runs")
ss = repo.table("store_skus")

st.markdown("**From Censored Sales to Better Orders.** Does recovering latent demand hidden by stockouts change "
            "replenishment decisions and create measurable business value in perishable retail?")

st.sidebar.header("Scenario")
ratio = st.sidebar.select_slider("Cost of a lost sale vs a spoiled unit (Cu/Co)", options=[0.25, 0.5, 1.0, 2.0, 4.0], value=1.0)
shelf = st.sidebar.select_slider("Shelf life (days, scenario)", options=[1, 3, 5, 7], value=3)
lead = st.sidebar.radio("Lead time (days, scenario)", [1, 2], horizontal=True, help="L=0 is equivalent to L=1 under end-of-day ordering (D-022).")
window = st.sidebar.radio("Evaluation window", ["external", "internal"], horizontal=True,
                          help="external = 7-day external holdout (eval.parquet); internal = internal test days 77-89")
sid = f"B-{window}-NONE-R{ratio}-S{shelf}-L{lead}"
row = sv[sv.scenario_id == sid].iloc[0]
rr = runs[runs.scenario_id == sid].set_index("pipeline")

rec = R["recovery"]
sel = R["selection"]["selected_method"]
fc = R["forecast"]
seg = "external" if window == "external" else "internal_test"
fo = fc[seg]["overall"]
cens = ss.censored_days_0_89.sum() / (len(ss) * 90)

st.subheader("1. Demand visibility")
c = st.columns(3)
kpi(c[0], "Series analysed", f"{len(ss):,}", f"Frozen cohort {meta['cohort_id']}, drawn automatically from 50,000 store-SKUs.")
kpi(c[1], "Store-SKU-days with a daytime stockout", fmt_pct(cens), "On these days recorded sales understate what customers wanted.")
kpi(c[2], "Mean Demand Visibility Score", fmt_num(ss.dvs.mean(), 1), "Share (0-100) of trading hours in stock, where demand is directly observed.")

st.subheader("2. Recovery and forecast")
t = rec["internal_test"][sel]["daily"]
c = st.columns(4)
kpi(c[0], "Recovery error (WAPE, controlled test)", fmt_pct(t["wape"]), f"{sel.replace('_', ' ')} on hidden, genuinely observed demand.")
kpi(c[1], "Recovery bias (WPE)", fmt_pct(t["wpe"], signed=True), "Close to 0 means recovered demand is neither inflated nor suppressed.")
kpi(c[2], "Forecast WAPE raw -> recovered", f"{fmt_pct(fo['raw']['wape'])} -> {fmt_pct(fo['recovered']['wape'])}",
    "Scored only on stockout-free target days, identical for both pipelines.")
kpi(c[3], "Forecast bias raw -> recovered", f"{fmt_pct(fo['raw']['wpe'], signed=True)} -> {fmt_pct(fo['recovered']['wpe'], signed=True)}",
    "Negative = systematic under-forecasting caused by censored history.")

st.subheader("3. Decision and business value (selected scenario)")
c = st.columns(5)
kpi(c[0], "Orders changed materially", fmt_pct(row.share_decisions_material_order_change), "Share of daily orders where raw and recovered policies differ by >=10% or >=1 unit.")
kpi(c[1], "Fill rate raw -> recovered", f"{fmt_pct(rr.loc['raw', 'fill_rate'])} -> {fmt_pct(rr.loc['recovered', 'fill_rate'])}", "Share of demand served from stock.")
kpi(c[2], "Spoilage rate raw -> recovered", f"{fmt_pct(rr.loc['raw', 'spoilage_rate'])} -> {fmt_pct(rr.loc['recovered', 'spoilage_rate'])}", "Share of received units that expired unsold.")
kpi(c[3], "Lost-sales rate raw -> recovered", f"{fmt_pct(rr.loc['raw', 'lost_sales_rate'])} -> {fmt_pct(rr.loc['recovered', 'lost_sales_rate'])}", "Share of demand not served.")
kpi(c[4], "Recovery value (REV)", fmt_pct(row.rev, signed=True),
    f"95% CI {fmt_pct(row.rev_ci_low, signed=True)} to {fmt_pct(row.rev_ci_high, signed=True)}. REV > 0: recovered policy has lower normalized cost.")
st.caption(ECON_LABEL + " Regime B uses reconstructed demand: observed on stockout-free days, recovered on stockout days (not ground truth).")

grid = sv[(sv.regime == "B") & (sv.window_name == window) & (sv.lead_time == lead)]
pos = int((grid.rev > 0).sum())
sig_pos = int((grid.rev_ci_low > 0).sum())
sig_neg = int((grid.rev_ci_high < 0).sum())
st.subheader("Key findings")
st.markdown(
    f"- **Censoring is common:** {fmt_pct(cens)} of cohort store-SKU-days have at least one daytime stockout hour.\n"
    f"- **Recovery ({sel.replace('_', ' ')})** reconstructs hidden demand with a daily WAPE of {fmt_pct(t['wape'])} and bias {fmt_pct(t['wpe'], signed=True)} "
    f"under controlled masking. Its decoupling score is {rec['rho_ds']['days_0_89'][sel]['rho_ds']:+.3f}, against {rec['rho_ds']['days_0_89']['raw_sales']['rho_ds']:+.3f} for raw sales (0 = fully decoupled).\n"
    f"- **Forecasting:** bias moves from {fmt_pct(fo['raw']['wpe'], signed=True)} (raw) to {fmt_pct(fo['recovered']['wpe'], signed=True)} (recovered) on the {window} window.\n"
    f"- **Business value across the {len(grid)} cost-ratio x shelf-life cells (L={lead}, {window}):** REV is positive in {pos}; "
    f"its 95% CI is entirely above zero in {sig_pos} and entirely below zero in {sig_neg}.\n"
    "- Forecast accuracy and business value are reported separately. A better forecast does not by itself prove better orders."
)
insight(
    st,
    what=f"Under Cu/Co = {ratio}, S = {shelf} days, L = {lead}: fill rate {fmt_pct(rr.loc['raw', 'fill_rate'])} -> {fmt_pct(rr.loc['recovered', 'fill_rate'])}, "
         f"spoilage rate {fmt_pct(rr.loc['raw', 'spoilage_rate'])} -> {fmt_pct(rr.loc['recovered', 'spoilage_rate'])}, REV {fmt_pct(row.rev, signed=True)}.",
    why="Correcting censoring raises orders. That reduces lost sales but can raise spoilage, and the cost ratio decides which effect dominates.",
    business="Where REV is positive with a CI above zero, using recovered demand in replenishment lowers mismatch cost under that scenario. Elsewhere the gain is uncertain or negative.",
    decision="Choose whether to replenish from recovered demand, by cost structure and shelf life; see Scenario Analysis and Portfolio for where to act.",
)
