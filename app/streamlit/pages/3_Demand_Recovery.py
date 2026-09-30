import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import backend_badge, fmt_num, fmt_pct, insight, kpi, page_setup, select_series  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION  # noqa: E402

page_setup(st, "Demand Recovery", ":material/healing:")
repo = Repository()
backend_badge(st, repo)
R = research_reports()
runs = repo.table("recovery_runs")
ss = repo.table("store_skus")
sel = R["selection"]["selected_method"]

st.subheader("Three recovery methods under controlled masking")
st.caption("Genuinely observed demand is hidden with realistic stockout episodes (empirical frequency, duration, timing and clustering), "
           "recovered, and compared with the hidden truth. Seeds 2000-2004 for validation, 3000 for the final test. "
           "rho_DS is computed on natural stockout days (source definition; 0 = recovered demand decoupled from stockouts).")
tbl = runs.pivot_table(index=["method"], columns=["segment", "level"], values=["wape", "wpe"]).round(4)
tbl.columns = [f"{a.upper()} {b} {c}" for a, b, c in tbl.columns]
st.dataframe(tbl, use_container_width=True)
rho = R["recovery"]["rho_ds"]["days_0_89"]
cov = {m: R["recovery"]["internal_test"][m]["conformal"]["empirical_coverage"] for m in R["recovery"]["internal_test"]}
c = st.columns(4)
kpi(c[0], "Selected method", sel.replace("_", " "), "Lowest validation daily WAPE, frozen before any test evaluation.")
kpi(c[1], "rho_DS raw sales", f"{rho['raw_sales']['rho_ds']:+.3f}", "Strong negative coupling: more stockout hours, lower recorded sales.")
kpi(c[2], f"rho_DS {sel.replace('_', ' ')}", f"{rho[sel]['rho_ds']:+.3f}", "Near zero: the recovered demand no longer tracks stockouts.")
kpi(c[3], "90% interval coverage (test)", fmt_pct(cov[sel]), "Conformal intervals calibrated on validation only; nominal 90%.")
st.info("Finding: Tobit and GBM over-predict hidden demand under controlled masking (bias about +50%). On real stockout days, "
        "demand in the remaining in-stock hours is genuinely higher (MNAR), and the ML models learn that coupling. Controlled masking "
        "hides demand independently of its level, so it penalises that behaviour. The masking protocol decides selection by design.")

st.subheader("Store-SKU view")
store, prod, row = select_series(st, ss)
d = repo.recovery_series(store, prod)
fig = go.Figure()
fig.add_trace(go.Scatter(x=d.date, y=d.recovered_upper, line=dict(width=0), showlegend=False, hoverinfo="skip"))
fig.add_trace(go.Scatter(x=d.date, y=d.recovered_lower, fill="tonexty", line=dict(width=0), name="90% recovery interval"))
fig.add_trace(go.Scatter(x=d.date, y=d.observed_sales, name="observed sales", mode="lines+markers"))
fig.add_trace(go.Scatter(x=d.date, y=d.recovered_seasonal, name="recovered: seasonal profile"))
fig.add_trace(go.Scatter(x=d.date, y=d.recovered_tobit, name="recovered: Tobit", visible="legendonly"))
fig.add_trace(go.Scatter(x=d.date, y=d.recovered_gbm, name="recovered: GBM", visible="legendonly"))
cd = d[d.censored]
fig.add_trace(go.Scatter(x=cd.date, y=[0] * len(cd), mode="markers", marker_symbol="line-ns-open", name="stockout day"))
fig.update_layout(height=420, yaxis_title="daily demand (normalized units)")
st.plotly_chart(fig, use_container_width=True)
conf = row.recovery_confidence
c = st.columns(4)
kpi(c[0], "Recovery Confidence", conf, CONFIDENCE_EXPLANATION.get(conf, ""))
kpi(c[1], "Median relative uncertainty", fmt_num(row.median_relative_uncertainty), "Interval width / estimate on stockout days 70-89.")
kpi(c[2], "Recovered vs observed (days 0-89)", fmt_pct(row.recovery_gap_share, signed=True), "Demand hidden by stockouts, as a share of recorded sales.")
kpi(c[3], "DVS", fmt_num(row.dvs, 1), f"{int(row.dvs_instock_hours):,} of {int(row.dvs_valid_hours):,} daytime hours in stock.")
t = R["recovery"]["recovery_confidence"]["ru_thresholds"]
st.caption(f"Confidence rule: RU = (U - L) / max(estimate, 1e-6). HIGH if RU <= {t[0]:.3f}, MEDIUM if <= {t[1]:.3f}, otherwise LOW "
           "(validation terciles). A series with no stockout day is labelled NOT_NEEDED.")
insight(
    st,
    what=f"Recorded sales understate demand by {fmt_pct(row.recovery_gap_share)} for this store-SKU; recovery confidence is {conf}.",
    why="Planning from recorded sales treats stockout-suppressed days as low-demand days.",
    business="Recovered demand shows the sales opportunity lost to stockouts, with an explicit uncertainty band.",
    decision="Use recovered demand as the planning signal when confidence is HIGH or MEDIUM; review LOW-confidence items manually.",
)
