import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import streamlit as st  # noqa: E402

from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import backend_badge, page_setup  # noqa: E402

page_setup(st, "Experiment Explorer", ":material/lab_profile:")
repo = Repository()
backend_badge(st, repo)
R = research_reports()

st.subheader("Experiment registry")
er = repo.table("experiment_runs")
phase = st.multiselect("Phase", sorted(er.phase.unique()))
v = er[er.phase.isin(phase)] if phase else er
st.dataframe(v, hide_index=True, use_container_width=True)
st.caption("A run is 'clean' only when every code/config file matched the recorded commit, including untracked and ignored files.")

st.subheader("Scenario results")
sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
st.dataframe(sv, hide_index=True, use_container_width=True)
st.subheader("Segment results (L = 1)")
seg = repo.table("segment_results")
st.dataframe(seg, hide_index=True, use_container_width=True)
st.subheader("Recovery and forecast runs")
st.dataframe(repo.table("recovery_runs"), hide_index=True, use_container_width=True)
st.dataframe(repo.table("forecast_runs"), hide_index=True, use_container_width=True)
st.subheader("Model versions")
st.dataframe(repo.table("model_versions"), hide_index=True, use_container_width=True)
with st.expander("Raw research reports (JSON)"):
    key = st.selectbox("Report", list(R))
    st.json(R[key], expanded=False)
