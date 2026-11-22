import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import ui  # noqa: E402
from ldr.app.build import build_info  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402

repo = Repository()
R = research_reports()
meta = repo.metadata()
coh = repo.table("cohorts")
er = repo.table("experiment_runs")
mv = repo.table("model_versions")

ui.page_header(st, "Evidence", "10", "Audit & Reproducibility", "Can the analysis be independently verified?",
               "Every result traces back to a pinned dataset revision, a frozen cohort, fixed seeds, versioned models and a clean Git commit.")
n_clean = int(er.clean.astype(bool).sum())
n_sup = int((er.status == "superseded").sum())
ui.kpis(st, [
    {"label": "Experiment runs", "value": f"{len(er)}", "tone": "rec", "meaning": f"{n_clean} recorded clean (code identical to the commit), {len(er) - n_clean} legacy record without a provenance check, {n_sup} superseded (not used for any result)."},
    {"label": "Model versions", "value": f"{len(mv)}", "tone": "neutral", "meaning": "Recovery checkpoints and content-hashed forecast models."},
    {"label": "Dataset", "value": "Pinned", "tone": "pos", "meaning": "Fixed Hugging Face revision; SHA-256 verified before every run."},
])


def kv(title: str, rows: list[tuple[str, str]]) -> str:
    body = "".join(f'<div style="display:grid;grid-template-columns:minmax(150px,38%) 1fr;gap:12px;padding:8px 0;border-top:1px solid #EEF2F6">'
                   f'<div style="color:#64748B;font-size:.82rem">{ui.esc(k)}</div><div style="color:#0F172A;font-size:.84rem;font-weight:600;'
                   f'word-break:break-all">{ui.esc(v)}</div></div>' for k, v in rows)
    return f'<div class="ldr-card"><div class="ldr-crumb">{ui.esc(title)}</div>{body}</div>'


c = coh.iloc[0] if len(coh) else None
latest = er.sort_values("run_timestamp").groupby("stage").tail(1).set_index("stage")


def last(stage, col):
    return str(latest.loc[stage, col]) if stage in latest.index else "NA"


man = R.get("manifest", {})
data_rows = [("Dataset", "FreshRetailNet-50K v1.0 (Dingdong-Inc), CC BY 4.0"), ("Revision", man.get("revision", "NA"))]
data_rows += [(f"SHA-256 {f['local_filename']}", f["sha256"]) for f in man.get("files", [])]
data_rows += [("Verified", man.get("verified_at_utc", "NA"))]
exp_rows = [("Cohort ID", c.cohort_id if c is not None else "NA"), ("Cohort hash", c.cohort_hash if c is not None else "NA"),
            ("Cohort seed", str(c.seed) if c is not None else "NA"), ("Masking seeds", "2000–2004 validation · 3000 final test"),
            ("Training seeds", "4000+ forecasting · 4001–4003 recovery subsamples"),
            ("Other seeds", "3100+ Regime A censoring · 7000 bootstrap · 8000–8004 cohort-size diagnostics"),
            ("Assumptions version", last("simulation_and_value", "assumptions_version"))]
# Active versions come from the served app_metadata (what the pages use); the frozen base forecast and superseded runs stay
# visible as history (UAT DL-05). forecast-1.1 extends forecast-1.0: it adds Q20/Q33.3/Q66.7/Q80 and reuses the frozen Q50.
fc_active, fc_base = meta.get("forecast_extension_version", "NA"), last("forecasting", "forecast_version")
model_rows = [("Recovery method", R.get("selection", {}).get("selected_method", "NA")), ("Recovery version", last("demand_recovery", "recovery_version")),
              ("Forecast model", last("forecasting", "forecast_model")),
              ("Active forecast version", f"{fc_active} (serves the final results: decision quantiles Q20, Q33.3, Q66.7, Q80 plus the frozen {fc_base} Q50)"),
              ("Active forecast experiment", meta.get("forecast_extension_experiment_id", "NA")),
              ("Base forecast (frozen)", f"{fc_base} ({last('forecasting', 'experiment_id')}): Q10–Q90 models; its Q50 is reused by {fc_active}")]
sup = er[er.status == "superseded"].sort_values("run_timestamp")


def _run_label(r) -> str:
    ver = next((v for v in (r.simulation_version, r.forecast_version) if isinstance(v, str) and v), None)
    return f"{r.stage.replace('_', ' ')}{' ' + ver if ver and r.stage == 'simulation_and_value' else ''} ({r.experiment_id})"


sup_txt = "; ".join(_run_label(r) for r in sup.itertuples()) or "none"
sim_rows = [("Active simulation version", meta.get("simulation_version", R.get("simulation", {}).get("version", "NA"))),
            ("Active simulation experiment", meta.get("simulation_experiment_id", "NA")),
            ("Superseded (kept for audit, not used)", sup_txt), ("Default scenario", meta.get("default_scenario", "NA")),
            ("Decision day", f"{meta.get('decision_day', 'NA')} ({meta.get('decision_date', '')})"), ("Economic label", meta.get("economics_label", ""))]
bi = build_info()
build_rows = [("Application version", bi["version"]), ("Git commit", bi["commit"] or "unknown"), ("Branch", bi["branch"] or "unknown"),
              ("Commit date", bi["commit_date"] or "unknown"), ("App process started", bi["started_at"])]
ui.render(st, '<div class="ldr-grid two">' + kv("Data provenance", data_rows) + kv("Experiment provenance", exp_rows) +
              kv("Model provenance", model_rows) + kv("Simulation provenance", sim_rows) + kv("Running application build", build_rows) + "</div>")

ui.section(st, "Experiment runs", "Each research stage, its commit and its status")
runs = er.sort_values("run_timestamp")[["run_timestamp", "phase", "stage", "status", "clean", "code_commit", "experiment_id"]].copy()
runs.insert(3, "version", [next((v for v in (sv, fv, rv) if isinstance(v, str) and v), "") for sv, fv, rv in
                           er.sort_values("run_timestamp")[["simulation_version", "forecast_version", "recovery_version"]].itertuples(index=False)])
runs["code_commit"] = runs.code_commit.str[:10]
runs["status"] = runs.status.str.title()
st.dataframe(runs, hide_index=True, width="stretch", column_config={
    "run_timestamp": "Run time (UTC)", "phase": st.column_config.NumberColumn("Phase", format="%d"), "stage": "Stage", "version": "Version", "status": "Status",
    "clean": st.column_config.CheckboxColumn("Clean"), "code_commit": "Commit", "experiment_id": "Experiment ID"})
st.caption("A run is clean only if every code and configuration file matched the commit, including untracked and ignored files. "
           "Superseded runs are kept for transparency and are not used for any result.")
with st.expander("Model versions (content hashes)"):
    nv = mv[mv.kind == "forecast"].version.value_counts()
    st.caption(f"Active: {fc_active} decision-quantile models ({int(nv.get(fc_active, 0))}). Frozen base: {fc_base} models ({int(nv.get(fc_base, 0))}), "
               f"whose Q50 is still used by {fc_active}. No record has been renamed or removed.")
    st.dataframe(mv, hide_index=True, width="stretch")

ui.section(st, "Decision history", "Manager decisions recorded in the Decision Room")
md = repo.manager_decisions()
if len(md):
    st.dataframe(md.assign(reason=md.reason.fillna("—"))[["decision_id", "created_at", "store_id", "product_id", "cost_ratio", "shelf_life", "pipeline",
                                                          "recommended_order", "override_order", "simulated_ntc", "recommended_ntc", "reason"]],
                 hide_index=True, width="stretch", column_config={
        "decision_id": st.column_config.NumberColumn("Decision #", format="%d"),
        "created_at": "Saved (UTC)", "store_id": "Store", "product_id": "SKU", "cost_ratio": "Cu/Co", "shelf_life": "Shelf life", "pipeline": "Signal",
        "recommended_order": st.column_config.NumberColumn("Recommended", format="%.2f"), "override_order": st.column_config.NumberColumn("Decided", format="%.2f"),
        "simulated_ntc": st.column_config.NumberColumn("Cost (decided)", format="%.2f"), "recommended_ntc": st.column_config.NumberColumn("Cost (recommended)", format="%.2f"),
        "reason": "Reason"})
    ui.render(st, '<div class="ldr-crumb" style="margin-top:1rem">Decision history events</div>')
    hist = repo.decision_history()
    if len(hist):
        st.dataframe(hist[["history_id", "at", "decision_id", "action", "store_id", "product_id", "old_override", "new_override", "actor"]]
                     .assign(action=hist.action.str.title()), hide_index=True, width="stretch", column_config={
            "history_id": st.column_config.NumberColumn("Event #", format="%d"), "at": "When (UTC)",
            "decision_id": st.column_config.NumberColumn("Decision #", format="%d"), "action": "Event", "store_id": "Store", "product_id": "SKU",
            "old_override": st.column_config.NumberColumn("Previous order", format="%.2f"),
            "new_override": st.column_config.NumberColumn("Decided order", format="%.2f"), "actor": "By"})
    else:
        ui.empty_state(st, "No decision history events recorded yet")
    st.caption("Every saved decision is a new record with a 'Created' history event; earlier decisions are never overwritten.")
else:
    local = st.session_state.get("local_decisions", [])
    if local:
        st.dataframe(pd.DataFrame(local), hide_index=True, width="stretch")
    ui.empty_state(st, "No manager decisions recorded yet" if repo.backend == "neon" else "Live database not configured",
                   "Decisions saved in 08 Decision Room appear here with their simulated consequences and history events.")
ui.callout(st, "Source of truth: the private GitHub repository (main). Methodology, decision log and assumption register are in <code>docs/</code>. "
               "The raw hourly dataset is never stored in the repository or the database.", "neutral")
