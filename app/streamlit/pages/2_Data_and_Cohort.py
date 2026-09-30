import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import backend_badge, fmt_num, fmt_pct, insight, kpi, page_setup  # noqa: E402

page_setup(st, "Data & Cohort", ":material/database:")
repo = Repository()
backend_badge(st, repo)
R = research_reports()
coh = repo.table("cohorts").iloc[0]
ss = repo.table("store_skus")
rep = repo.table("cohort_representativeness")
prof = R["profile"]

c = st.columns(4)
kpi(c[0], "Population", "50,000 store-SKUs", "898 stores, 18 cities, 865 products; all series are complete (97 days).")
kpi(c[1], "Frozen cohort", f"{coh.n_series:,}", f"{coh.cohort_id}, the smallest candidate size (5k/7k/9k) meeting all predefined criteria.")
kpi(c[2], "Cohort seed", str(coh.seed), "Fixed before selection; the cohort is reproducible bit for bit.")
kpi(c[3], "Mean DVS", fmt_num(ss.dvs.mean(), 1), "Directly observable share of daytime trading hours (0-100).")

st.subheader("Dataset")
seg = prof["split"]["segments"]
st.dataframe(pd.DataFrame([{"segment": k, "first date": v["first_date"], "last date": v["last_date"], "days": v["n_days"]} for k, v in seg.items()]),
             hide_index=True, use_container_width=True)
st.caption(f"FreshRetailNet-50K v1.0, revision `{coh.dataset_revision}`. SHA-256 train `{coh.dataset_sha256_train[:16]}…`, "
           f"eval `{coh.dataset_sha256_eval[:16]}…`. CC BY 4.0; Wang et al., arXiv:2505.16319.")

st.subheader("Population vs cohort (representativeness)")
dim = st.selectbox("Dimension", sorted(rep.dimension.unique()), index=sorted(rep.dimension.unique()).index("volume_tier"))
d = rep[rep.dimension == dim].melt(id_vars=["level"], value_vars=["population_share", "cohort_share"], var_name="group", value_name="share")
st.plotly_chart(px.bar(d, x="level", y="share", color="group", barmode="group"), use_container_width=True)
r = R["representativeness"]
st.caption("Total variation distance: " + ", ".join(f"{k} {v:.4f}" for k, v in r["tvd"].items()) +
           ". Standardized mean differences: " + ", ".join(f"{k} {v:+.4f}" for k, v in r["smd"].items()) +
           ". Criteria: TVD <= 0.05 and |SMD| <= 0.10.")
st.dataframe(pd.DataFrame([{k: v for k, v in s.items() if k in ("n", "passes", "max_abs_smd", "max_tvd", "min_cell", "estimated_working_set_gb")}
                           for s in R["size_selection"]]), hide_index=True, use_container_width=True)

st.subheader("Stockout patterns")
h = prof["hourly"]
hours = pd.DataFrame({"hour": range(24), "stockout rate": h["stockout_rate_by_hour"]["train_file"],
                      "mean in-stock sales (TRAIN)": h["trn_mean_sales_by_hour_instock"]})
cc = st.columns(2)
cc[0].plotly_chart(px.line(hours, x="hour", y="stockout rate", markers=True, title="Share of store-SKUs out of stock, by hour"), use_container_width=True)
cc[1].plotly_chart(px.bar(hours, x="hour", y="mean in-stock sales (TRAIN)", title="Demand profile when in stock"), use_container_width=True)
cc = st.columns(2)
cc[0].plotly_chart(px.histogram(ss, x="dvs", nbins=40, color="volume_tier", title="Demand Visibility Score by volume tier"), use_container_width=True)
cc[1].plotly_chart(px.histogram(ss, x="trn_stockout_share", nbins=40, color="stockout_tier", title="Stockout-intensity tiers (natural breaks)"), use_container_width=True)
thr = R["cohort"]["config"]["tiers"]
st.caption(f"Volume tiers use ABC classification (cumulative TRAIN volume 80/15/5%): A >= {thr['volume']['A_min_volume']:.1f}, "
           f"B >= {thr['volume']['B_min_volume']:.1f}. Stockout tiers use natural breaks at {', '.join(f'{b:.3f}' for b in thr['stockout']['breaks'])} "
           "(share of 06:00-21:59 hours out of stock, TRAIN days).")
insight(
    st,
    what=f"{fmt_pct(ss.censored_days_0_89.sum() / (len(ss) * 90))} of cohort store-SKU-days have a daytime stockout. Stockouts peak in the evening and overnight.",
    why="Sales recorded during stockouts understate demand, so any forecast trained on them inherits the gap.",
    business="Low-DVS store-SKUs are where recorded sales are least reliable as a planning signal.",
    decision="Prioritise demand recovery and replenishment review for low-visibility, high-stockout segments.",
)
