import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import whatif  # noqa: E402
from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import ECON_LABEL, backend_badge, fmt_num, fmt_pct, insight, page_setup, select_series  # noqa: E402

page_setup(st, "Simulation", ":material/science:")
repo = Repository()
backend_badge(st, repo)
runs = repo.table("simulation_runs").merge(repo.table("scenarios"), on="scenario_id")
ss = repo.table("store_skus")

st.sidebar.header("Scenario")
ratio = st.sidebar.select_slider("Cu/Co", options=[0.25, 0.5, 1.0, 2.0, 4.0], value=1.0)
shelf = st.sidebar.select_slider("Shelf life (days)", options=[1, 3, 5, 7], value=3)
window = st.sidebar.radio("Window", ["external", "internal"], horizontal=True)
lead = st.sidebar.radio("Lead time", [1, 2], horizontal=True)
sid = f"B-{window}-NONE-R{ratio}-S{shelf}-L{lead}"
r = runs[runs.scenario_id == sid].set_index("pipeline")
st.subheader(f"Portfolio outcome: {sid}")
cols = ["lost", "spoilage", "fill_rate", "lost_sales_rate", "spoilage_rate", "inventory_exposure", "ntc"]
st.dataframe(r[cols].T.rename(columns={"raw": "raw-sales policy", "recovered": "recovered-demand policy"}).round(4), use_container_width=True)
st.caption("Pooled over the cohort on scored days (after the 7-day burn-in). The same demand trajectory, window, shelf life, lead time, "
           "cost ratio and zero initial state apply to both policies. " + ECON_LABEL)

st.subheader("One store-SKU: daily trajectory (external window, L = 1)")
store, prod, row = select_series(st, ss)
wi = repo.whatif_series(store, prod)
tr = []
for p in ("raw", "recovered"):
    t = whatif.run(wi, p, ratio, shelf)["trajectory"].assign(policy=p)
    tr.append(t)
tr = pd.concat(tr)
st.plotly_chart(px.line(tr.melt(id_vars=["day", "policy"], value_vars=["demand", "sales", "end_on_hand", "lost", "spoilage"]),
                        x="day", y="value", color="variable", facet_row="policy", markers=True, height=520), use_container_width=True)
st.caption("Days 83-89 are the unscored burn-in; days 90-96 are scored. Demand on days 83-96 is the Regime B trajectory "
           "(observed on stockout-free days, recovered otherwise).")
tot = {p: whatif.run(wi, p, ratio, shelf)["totals"] for p in ("raw", "recovered")}
insight(
    st,
    what=f"For this store-SKU the recovered policy has normalized cost {fmt_num(tot['recovered']['ntc'])}, against {fmt_num(tot['raw']['ntc'])} for the raw policy; "
         f"fill rate {fmt_pct(tot['raw']['fill_rate'])} -> {fmt_pct(tot['recovered']['fill_rate'])}.",
    why="The simulator censors its own sales (sales = min(demand, stock)) and expires stock under FEFO, so both policies face identical conditions.",
    business="The trajectory shows where stock runs out or spoils under each policy.",
    decision="Check whether the extra stock ordered from recovered demand is actually sold before it expires.",
)
