import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from ldr.app import story as S  # noqa: E402
from ldr.app import ui  # noqa: E402
from ldr.app.data import Repository, research_reports  # noqa: E402
from ldr.app.ui import fmt_pct  # noqa: E402

repo = Repository()
R = research_reports()
F = S.collect(repo, R)
prof, cm, man = R.get("profile", {}), R.get("cohort", {}), R.get("manifest", {})
seg = prof.get("split", {}).get("segments", {})

ui.page_header(st, "Evidence", "09", "Methodology & Evidence", "How was the analysis conducted?",
               "Every step below was fixed before the test data was used. Each card summarises the step; expand it for the technical evidence. "
               "The raw registry and reports are at the end.")
STEPS = ["Data", "Audit", "Cohort", "Censoring & masking", "Demand recovery", "Forecasting", "Inventory experiment", "Economic evaluation"]
ui.flow(st, [(s, "") for s in STEPS], active=set(STEPS))


def step(n: int, title: str, summary: str):
    box = st.container(border=True)
    ui.render(box, f'<div class="ldr-crumb">Step {n:02d}</div>'
                   f'<div style="font-weight:700;color:#0F172A;font-size:1.05rem">{ui.esc(title)}</div>'
                   f'<div class="ldr-sub" style="color:#334155;margin-top:.3rem">{summary}</div>')
    return box.expander(f"Technical evidence: {title.lower()}")


with step(1, "Data", f"FreshRetailNet-50K v1.0 (Dingdong-Inc, CC BY 4.0): hourly sales and stock status for "
                     f"{prof.get('id_consistency', {}).get('series_train', 0):,} store-SKUs in {prof.get('id_consistency', {}).get('n_city_id', 0)} cities. "
                     f"Revision {ui.esc(man.get('revision', '')[:12])}…, checksums verified."):
    if seg:
        st.dataframe(pd.DataFrame([{"Segment": k.replace("_", " ").title(), "First date": v["first_date"], "Last date": v["last_date"], "Days": v["n_days"],
                                    "Use": {"TRAIN": "fit models", "VALIDATION": "select & calibrate", "INTERNAL_TEST": "test",
                                            "EXTERNAL": "final holdout"}.get(k, "")} for k, v in seg.items()]), hide_index=True, width="stretch")
    st.caption("Chronological split only; the external holdout (eval.parquet) was used for nothing but final evaluation.")

with step(2, "Audit", "No observation was deleted, corrected or imputed. Stock-status encoding was verified on every row, and anomalies are logged and kept."):
    h = prof.get("hourly", {})
    c = h.get("stock_hour6_22_cnt_consistency", {})
    st.markdown(f"- Stock status values: {', '.join(f'{k}: {v:,}' for k, v in h.get('hours_stock_status_value_counts', {}).items())}\n"
                f"- Daily stockout count = hourly status sum over 06:00–21:59 on {c.get('matches', {}).get('idx6_21', 0):,} of {c.get('valid_rows_checked', 0):,} rows\n"
                f"- Malformed rows: {sum(h.get('malformed_rows', {}).values())} · invalid sales values: {sum(h.get('sale_invalid_elements', {}).values())}\n"
                "- Full log: `artifacts/reports/data_quality/`")

with step(3, "Cohort", f"{cm.get('n_series', 0):,} complete store-SKUs ({ui.esc(cm.get('cohort_id', ''))}), drawn automatically by stratified systematic sampling "
                       f"(seed {cm.get('config', {}).get('seed', '')}) from {cm.get('population_eligible', 0):,} eligible series. "
                       "Size chosen by a predefined representativeness rule."):
    rep = R.get("representativeness", {})
    if rep:
        st.dataframe(pd.DataFrame([{"Check": "Total variation distance", "Dimension": k, "Value": round(v, 4)} for k, v in rep["tvd"].items()] +
                                  [{"Check": "Standardized mean difference", "Dimension": k, "Value": round(v, 4)} for k, v in rep["smd"].items()]), hide_index=True, width="stretch")

lib = R.get("recovery", {}).get("masking_library", {})
with step(4, "Censoring & masking", "True demand during real stockouts is unobservable, so recovery is validated by hiding demand that was observed. Hiding "
                                    f"uses {lib.get('n_episodes', 0):,} real stockout episodes (timing, duration and day-to-day clustering), 5 validation replications "
                                    "(seeds 2000–2004) and one final test draw (seed 3000)."):
    st.markdown("- Only stockout-free days are hidden; hidden hours receive sales = 0 and stock status = out of stock, exactly like a natural stockout.\n"
                "- Strata: volume tier × city × category, with documented fallbacks.\n"
                f"- Library: {lib.get('n_strata', 0)} strata; day-level stockout incidence {fmt_pct(lib.get('day_incidence'))}, persistence {fmt_pct(lib.get('day_persistence'))}.")

with step(5, "Demand recovery", f"Three methods (seasonal profile, Tobit, gradient-boosted), all fitted on the training period. "
                               f"<b>{ui.esc((F['method'] or '').replace('_', ' ').capitalize())}</b> was selected by lowest validation error before testing. "
                               f"Uncertainty: 90% conformal intervals (test coverage {fmt_pct(F['coverage'])})."):
    if F["methods"]:
        st.dataframe(pd.DataFrame([{"Method": m, "Validation daily WAPE": v["val_wape"], "Test daily WAPE": v["wape"], "Test daily WPE": v["wpe"],
                                    "rho_DS": v["rho"], "PI90 coverage": v["cov"]} for m, v in F["methods"].items()]),
                     hide_index=True, width="stretch", column_config={k: st.column_config.NumberColumn(format="percent")
                                                                      for k in ("Validation daily WAPE", "Test daily WAPE", "Test daily WPE", "PI90 coverage")})
    st.caption("rho_DS follows the FreshRetailNet-50K paper (Eq. 6) and its reference implementation, computed on natural stockout days.")

with step(6, "Forecasting", "LightGBM direct 7-horizon quantile models, trained twice with identical features, hyperparameters and seeds: once on recorded "
                           "sales, once on recovered demand. Only stockout-free target days are scored; no future weather or promotions are used."):
    rows = []
    for s_ in ("validation", "internal_test", "external"):
        fc = F[f"fc_{s_}"]
        if fc:
            rows.append({"Segment": s_.replace("_", " "), "WAPE raw": fc["wape_raw"], "WAPE recovered": fc["wape_rec"], "WPE raw": fc["wpe_raw"],
                         "WPE recovered": fc["wpe_rec"], "Target-days": fc["n"]})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={k: st.column_config.NumberColumn(format="percent") for k in ("WAPE raw", "WAPE recovered", "WPE raw", "WPE recovered")})

sim = R.get("simulation", {})
with step(7, "Inventory experiment", "Newsvendor ordering at the critical ratio, simulated daily with FEFO batches and shelf-life expiry. "
                                    "Sales = min(demand, stock); 7-day unscored warm-up; identical conditions for both signals. "
                                    f"Regime A uses {sim.get('regime_a', {}).get('n_series', 0)} known-demand store-SKUs; Regime B uses the full cohort."):
    st.markdown("- Cost ratios Cu/Co ∈ {0.25, 0.5, 1, 2, 4}, ordered at the exact critical-ratio quantiles Q20, Q33.3, Q50, Q66.7, Q80; "
                "shelf life ∈ {1, 3, 5, 7} days; lead time 1 day (a 2-day lead time is kept as a secondary sensitivity; 0 ≡ 1).\n"
                "- A new order is placed every day from the T+1 forecast and the current inventory position: order = max(0, quantile − position).\n"
                "- Regime A: known demand on fully observable days; artificial stockouts imposed on the forecasting history at four intensities.\n"
                "- Regime B: reconstructed demand (observed or recovered). It is not ground truth.")

with step(8, "Economic evaluation", f"Normalized Total Cost NTC = (Cu × lost sales + spoilage) ÷ demand; ΔNTC% (REV) = relative reduction vs the raw policy, "
                                   f"with paired bootstrap 95% CIs over store-SKU series. {ui.esc(ui.ECON_LABEL)}"):
    sv = F["sv"]
    st.dataframe(sv.groupby(["regime", "window_name", "intensity", "lead_time"]).agg(
        scenarios=("rev", "size"), mean_rev=("rev", "mean"), ci_above_zero=("rev_ci_low", lambda x: int((x > 0).sum())),
        ci_below_zero=("rev_ci_high", lambda x: int((x < 0).sum()))).reset_index(), hide_index=True, width="stretch",
        column_config={"mean_rev": st.column_config.NumberColumn("mean ΔNTC% (REV)", format="percent")})

ui.section(st, "Limitations", "What this analysis does not claim")
ui.render(st, '<div class="ldr-grid two">' + "".join(f'<div class="ldr-card"><div class="ldr-sub" style="color:#334155">{t}</div></div>' for t in (
    "<b>One retailer, one quarter.</b> The results come from 90 + 7 days of one fresh-retail chain.",
    "<b>Normalized units.</b> The dataset has no prices, so value is relative cost, never AED/USD.",
    "<b>Assumed operations.</b> Shelf life and lead time are scenarios, not observed product facts.",
    "<b>Reconstructed demand.</b> Regime B evaluates against recovered demand, which leans optimistic; Regime A is the controlled check but covers only fully observable items.",
    "<b>Open-loop simulation.</b> Forecasts use the historical record, not the simulator's own censored sales.",
    "<b>Protocol-dependent selection.</b> The recovery method was chosen by controlled masking, which does not reproduce demand-driven stockouts.")) + "</div>")

ui.section(st, "Raw evidence", "Registry, scenario results and reports")
with st.expander("Experiment registry"):
    er = repo.table("experiment_runs")
    st.dataframe(er[["experiment_id", "phase", "stage", "status", "clean", "code_commit", "run_timestamp", "cohort_id", "seed", "notes"]],
                 hide_index=True, width="stretch")
with st.expander("All scenario results"):
    st.dataframe(F["sv"], hide_index=True, width="stretch")
with st.expander("Segment results (lead time 1)"):
    st.dataframe(repo.table("segment_results"), hide_index=True, width="stretch")
with st.expander("Recovery runs and forecast runs"):
    st.dataframe(repo.table("recovery_runs"), hide_index=True, width="stretch")
    st.dataframe(repo.table("forecast_runs"), hide_index=True, width="stretch")
with st.expander("Model versions"):
    st.dataframe(repo.table("model_versions"), hide_index=True, width="stretch")
with st.expander("Research reports (raw JSON)"):
    key = st.selectbox("Report", list(R), key="mx_report")
    st.json(R[key], expanded=False)
