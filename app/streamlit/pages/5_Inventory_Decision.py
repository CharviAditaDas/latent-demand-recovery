import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import whatif  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import ECON_LABEL, backend_badge, fmt_num, fmt_pct, insight, page_setup, select_series  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION  # noqa: E402

page_setup(st, "Inventory Decision", ":material/inventory_2:")
repo = Repository()
backend_badge(st, repo)
ss = repo.table("store_skus")
pi = repo.table("portfolio_indicators")
meta = repo.metadata()

st.caption(f"Decision: order placed at the end of day 89 ({meta.get('decision_date')}), arriving the next morning (L = 1). "
           "Consequences are simulated on the external holdout days 90-96 against the reconstructed demand trajectory (Regime B).")
st.sidebar.header("1-2. Select store and SKU")
store, prod, row = select_series(st, ss)
st.sidebar.header("Scenario")
ratio = st.sidebar.select_slider("Cu/Co (lost-sale vs spoilage cost)", options=[0.25, 0.5, 1.0, 2.0, 4.0], value=1.0)
shelf = st.sidebar.select_slider("Shelf life (days)", options=[1, 3, 5, 7], value=3)
pipeline = st.sidebar.radio("Demand signal for the recommendation", ["recovered", "raw"], horizontal=True)

rec = repo.recovery_series(store, prod)
recent = rec[rec.day.between(62, 89)]
st.subheader("3-4. Observed vs recovered demand (last 28 days)")
st.plotly_chart(px.line(recent.melt(id_vars="date", value_vars=["observed_sales", "recovered_seasonal"]), x="date", y="value", color="variable",
                        markers=True, height=280), use_container_width=True)

f = repo.forecast_series(store, prod)
g = f[f.origin_day == 89][["horizon", "raw_q50", "recovered_q50", "raw_q10", "raw_q90", "recovered_q10", "recovered_q90"]]
st.subheader("5. Seven-day forecast (origin day 89)")
st.dataframe(g.round(3), hide_index=True, use_container_width=True)

dec = repo.decisions_series(store, prod)
d = dec[(dec.cost_ratio == ratio) & (dec.shelf_life == shelf)].iloc[0]
cr = d.critical_ratio
st.subheader("6. Recommended order and its explanation")
expl = pd.DataFrame([
    ("Current on-hand (end of day 89)", fmt_num(d[f"on_hand_{pipeline}"]), "Usable stock carried into tomorrow after tonight's expiry."),
    ("Outstanding inventory", fmt_num(d[f"outstanding_{pipeline}"]), "Nothing is in transit under a 1-day lead time."),
    ("Forecast (median, day 90)", fmt_num(d[f"forecast_q50_{pipeline}"]), f"Tomorrow's most likely demand, from the {pipeline} pipeline."),
    ("Relevant quantile", f"q = {cr:.4f}", "The demand level to cover, set by the cost ratio."),
    ("Critical ratio", f"{cr:.4f}", "CR = Cu / (Cu + Co)."),
    ("Cost ratio Cu/Co", f"{ratio}", "How costly a lost sale is relative to a spoiled unit (normalized)."),
    ("Lead time", "1 day", "Order at end of day, delivery next morning (scenario assumption)."),
    ("Shelf life", f"{shelf} days", "Scenario, not an observed SKU fact."),
    ("Order-up-to level", fmt_num(d[f"order_up_to_{pipeline}"]), "Direct LightGBM quantile forecast at the CR."),
    ("Recommended order", fmt_num(d[f"recommended_order_{pipeline}"]), "max(0, order-up-to − on-hand − outstanding)."),
    ("Expected lost sales (days 90-96)", fmt_num(d[f"sim_lost_{pipeline}"]), "Simulated, normalized units."),
    ("Expected spoilage (days 90-96)", fmt_num(d[f"sim_spoilage_{pipeline}"]), "Simulated, normalized units."),
    ("Normalized cost (NTC)", fmt_num(d[f"sim_ntc_{pipeline}"]), ECON_LABEL),
    ("Recovery Confidence", row.recovery_confidence, CONFIDENCE_EXPLANATION.get(row.recovery_confidence, "")),
    ("Decision risk", pi[(pi.store_id == store) & (pi.product_id == prod)].iloc[0].dri_level,
     "Drivers: " + pi[(pi.store_id == store) & (pi.product_id == prod)].iloc[0].dri_drivers),
], columns=["Decision factor", "Value", "Business interpretation"])
st.dataframe(expl, hide_index=True, use_container_width=True)
c = st.columns(3)
c[0].metric("Raw-sales recommendation", fmt_num(d.recommended_order_raw))
c[1].metric("Recovered-demand recommendation", fmt_num(d.recommended_order_recovered),
            delta=fmt_num(d.recommended_order_recovered - d.recommended_order_raw))
c[2].metric("Decision change", "material" if d.material_order_change else "not material", help=">=10% or >=1 normalized unit")

st.subheader("7-8. Manager override: simulate the consequences")
wi = repo.whatif_series(store, prod)
base = whatif.run(wi, pipeline, ratio, shelf)
rec_q = base["totals"]["recommended_order"]
choice = st.radio("Order to evaluate", ["Recommended", "+10%", "-10%", "Custom"], horizontal=True)
q = {"Recommended": rec_q, "+10%": rec_q * 1.1, "-10%": rec_q * 0.9}.get(choice)
if choice == "Custom":
    q = st.number_input("Custom order quantity (normalized units)", min_value=0.0, value=float(round(rec_q, 2)), step=0.1)
res = whatif.compare(wi, pipeline, ratio, shelf, float(q))
o, b = res["override"]["totals"], res["recommended"]["totals"]
c = st.columns(5)
c[0].metric("Order", fmt_num(q), delta=fmt_num(q - rec_q))
c[1].metric("Lost sales", fmt_num(o["lost"]), delta=fmt_num(o["lost"] - b["lost"]), delta_color="inverse")
c[2].metric("Spoilage", fmt_num(o["spoilage"]), delta=fmt_num(o["spoilage"] - b["spoilage"]), delta_color="inverse")
c[3].metric("Fill rate", fmt_pct(o["fill_rate"]), delta=fmt_pct(o["fill_rate"] - b["fill_rate"], signed=True))
c[4].metric("Normalized cost", fmt_num(o["ntc"]), delta=fmt_num(o["ntc"] - b["ntc"]), delta_color="inverse")
traj = res["override"]["trajectory"]
st.plotly_chart(px.bar(traj[traj.scored].melt(id_vars="day", value_vars=["sales", "lost", "spoilage", "end_on_hand"]), x="day", y="value",
                       color="variable", barmode="group", height=300, title="Simulated days 90-96 with this order"), use_container_width=True)
reason = st.text_input("Reason for override (optional)")
if st.button("Save manager decision", type="primary"):
    payload = {"store_id": store, "product_id": prod, "decision_day": 89, "cost_ratio": ratio, "shelf_life": shelf, "lead_time": 1,
               "pipeline": pipeline, "recommended_order": float(rec_q), "override_order": float(q), "reason": reason or None,
               "simulated_lost": o["lost"], "simulated_spoilage": o["spoilage"], "simulated_fill_rate": o["fill_rate"],
               "simulated_ntc": o["ntc"], "recommended_ntc": b["ntc"]}
    did = repo.save_manager_decision(payload)
    if did:
        st.success(f"Saved decision #{did} to Neon (decision_history updated).")
    else:
        st.session_state.setdefault("local_decisions", []).append(payload)
        st.warning("Neon is not configured: the decision is kept for this session only.")
insight(
    st,
    what=f"The {pipeline} pipeline recommends ordering {fmt_num(rec_q)} units; your choice changes normalized cost by {fmt_num(o['ntc'] - b['ntc'])}.",
    why="The order trades lost sales against spoilage, and the cost ratio and shelf life set the balance.",
    business="Overrides are simulated with the same validated engine as the research, so their consequences are comparable.",
    decision="Accept or override the recommended order and record the reason.",
)
