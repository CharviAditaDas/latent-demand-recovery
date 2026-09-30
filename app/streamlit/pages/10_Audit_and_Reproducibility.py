import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import backend_badge, page_setup  # noqa: E402

page_setup(st, "Audit & Reproducibility", ":material/verified:")
repo = Repository()
backend_badge(st, repo)
R = research_reports()
coh = repo.table("cohorts").iloc[0]
er = repo.table("experiment_runs")
last = {s: er[er.stage == s].sort_values("run_timestamp").iloc[-1] for s in er.stage.unique()}

rows = [
    ("Dataset", "FreshRetailNet-50K v1.0 (Dingdong-Inc), CC BY 4.0"),
    ("Dataset revision", coh.dataset_revision),
    ("SHA-256 train.parquet", coh.dataset_sha256_train),
    ("SHA-256 eval.parquet", coh.dataset_sha256_eval),
    ("Cohort ID", coh.cohort_id),
    ("Cohort hash", coh.cohort_hash),
    ("Cohort seed", str(coh.seed)),
    ("Masking seeds", "2000-2004 (validation), 3000 (final test)"),
    ("Training seeds", "4000+ (LightGBM), 4001-4003 (recovery subsamples)"),
    ("Other seeds", "3100+ (Regime A censoring), 7000 (bootstrap), 8000-8004 (cohort-size diagnostics)"),
    ("Recovery method / version", f"{R['selection']['selected_method']} / recovery-1.0"),
    ("Forecast model / version", "LightGBM direct 7-horizon quantile / forecast-1.0"),
    ("Simulation version", R["simulation"].get("version", "")),
    ("Assumptions version", str(last.get("simulation_and_value", er.iloc[-1]).assumptions_version)),
    ("Default scenario", repo.metadata().get("default_scenario", "")),
]
for stage, r in last.items():
    rows.append((f"Last run: {stage}", f"{r.experiment_id} | commit {r.code_commit[:10]} | clean={r.clean} | {r.run_timestamp}"))
st.dataframe(pd.DataFrame(rows, columns=["Item", "Value"]), hide_index=True, use_container_width=True)
st.caption("Source of truth: private GitHub repository CharviAditaDas/latent-demand-recovery (main). Methodology v2, the decision log and the "
           "assumption register live in docs/. The raw dataset is never stored in the repository or the database.")

st.subheader("Manager decisions (human-in-the-loop log)")
md = repo.manager_decisions()
if md.empty:
    local = st.session_state.get("local_decisions", [])
    st.write("No decisions stored in Neon yet." if repo.backend == "neon" else "Neon not configured.")
    if local:
        st.dataframe(pd.DataFrame(local), hide_index=True, use_container_width=True)
else:
    st.dataframe(md, hide_index=True, use_container_width=True)
