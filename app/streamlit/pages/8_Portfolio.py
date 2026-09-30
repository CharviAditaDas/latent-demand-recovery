import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository  # noqa: E402
from ldr.app.ui import backend_badge, fmt_pct, insight, kpi, page_setup  # noqa: E402

page_setup(st, "Portfolio / Intervention View", ":material/view_list:")
repo = Repository()
backend_badge(st, repo)
ss = repo.table("store_skus").merge(repo.table("stores"), on="store_id").merge(repo.table("skus"), on="product_id")
df = ss.merge(repo.table("portfolio_indicators"), on=["store_id", "product_id"])
meta = repo.metadata()

st.sidebar.header("Filters")
f = df.copy()
for col, label in (("city_id", "City"), ("first_category_id", "Category"), ("volume_tier", "Volume tier"),
                   ("stockout_tier", "Stockout intensity"), ("recovery_confidence", "Recovery confidence"), ("dri_level", "Decision risk")):
    opts = sorted(df[col].dropna().unique().tolist())
    chosen = st.sidebar.multiselect(label, opts)
    if chosen:
        f = f[f[col].isin(chosen)]
if st.sidebar.checkbox("Material forecast divergence only"):
    f = f[f.flag_material_divergence]
if st.sidebar.checkbox("Decision change only"):
    f = f[f.flag_order_change]
impact = st.sidebar.radio("Economic impact (default scenario)", ["any", "recovered better (REV > 0)", "raw better (REV < 0)"])
if impact.startswith("recovered"):
    f = f[f.default_rev > 0]
elif impact.startswith("raw"):
    f = f[f.default_rev < 0]

c = st.columns(4)
kpi(c[0], "Store-SKUs in view", f"{len(f):,}", "After filters.")
kpi(c[1], "High decision risk", f"{(f.dri_level == 'HIGH').sum():,}", "Two or more risk drivers, or a major order change.")
kpi(c[2], "With a stockout opportunity", f"{(f.opportunity_flags > 0).sum():,}", "At least one evidence flag present.")
kpi(c[3], "Recovered policy better", fmt_pct((f.default_rev > 0).mean() if len(f) else float("nan")),
    f"Share with REV > 0 in {meta.get('default_scenario')}.")

st.subheader("Stockout Opportunity Map")
st.caption("Evidence flags (no composite score): stockout exposure (tier Medium/High), recovered demand > observed (>=10% or >=1 unit/day), "
           "material forecast divergence, material order change, and material outcome change (|ΔNTC| >= 10%) in the default scenario.")
agg = f.groupby(["city_id", "first_category_id"]).agg(series=("store_id", "size"), opportunities=("opportunity_flags", lambda s: int((s > 0).sum()))).reset_index()
st.plotly_chart(px.density_heatmap(agg, x="first_category_id", y="city_id", z="opportunities", histfunc="sum", height=420,
                                   title="Store-SKUs with at least one opportunity flag, by city and category"), use_container_width=True)
flag_cols = ["flag_stockout_exposure", "flag_recovered_gt_observed", "flag_material_divergence", "flag_order_change", "flag_outcome_change"]
show = ["store_id", "product_id", "city_id", "first_category_id", "volume_tier", "stockout_tier", "dvs", "recovery_confidence",
        *flag_cols, "opportunity_flags", "dri_level", "dri_drivers", "rel_divergence_h1", "order_change_rel", "default_rev"]
st.dataframe(f.sort_values(["opportunity_flags", "dri_level"], ascending=[False, True])[show].round(3), hide_index=True, use_container_width=True)
st.download_button("Download filtered portfolio (CSV)", f[show].to_csv(index=False), "portfolio.csv", "text/csv")
insight(
    st,
    what=f"{(f.opportunity_flags > 0).sum():,} of {len(f):,} store-SKUs in view show evidence of a stockout opportunity; {(f.dri_level == 'HIGH').sum():,} carry high decision risk.",
    why="Recovery changes decisions only where censoring is substantial and forecasts or orders actually move.",
    business="This narrows attention to the items where the planning signal matters.",
    decision="Prioritise review of HIGH-risk items with multiple flags; the listed drivers say why each item is flagged.",
)
