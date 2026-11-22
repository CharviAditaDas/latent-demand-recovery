# Changelog

All notable changes are recorded here. Dates are ISO-8601.

## 2026-11-22: Final UAT, live verification, cleanup and project closure (documentation only)
No code, research, model, artifact, schema or database change. Authoritative record: `docs/uat_closure_2026-11-22.md` (now CLOSED).
- **Final UAT (build `7781d97`, v0.2.0):** 317/317 approved cases, 40/40 scenario cells and 11/11 live Streamlit sections passed. Live
  manager-decision save through the UI, persistence after reload, CSV, responsive (390/768/1024/1440 px), navigation/state, security and
  research-anchor checks passed. No blocking defect remains.
- **Runtime recovery:** runtime/module-cache errors first seen on pages 06, 07, 08 and 10 of the deployed app disappeared after a
  Streamlit reboot; the pages then passed. No code fix was needed.
- **Controlled UAT cleanup:** the temporary production probe #22 and the live UI decision #23, with their history events, were removed by
  the owner-side cleanup. `manager_decisions` and `decision_history` are back to 0 rows; no other table changed; fingerprints match the
  pre-UAT baseline.
- **Database integrity:** 28 tables, migrations 001–003, 28 PK, 20 FK, 22 CHECK, 1 unique, 141 NOT NULL constraints and 36 indexes valid;
  cohort COH-5000-7f0b57bf (5,000) unchanged; sim-1.1 / forecast-1.1 active; app-role permissions unchanged.
- **Documentation:** README, `docs/deployment.md` and `docs/resume_evidence_pack.md` status statements updated to the closed state.
- **Known non-blocking observation:** the page 07 portfolio CSV keeps stored confidence codes (e.g. `HIGH`) while the UI shows labels
  (DL-03 design).

## 2026-11-22: UAT closure (product fixes only; no research change)
Baseline: final UAT 317/317 PASS, 40/40 scenario cells, 15/15 anchors, 0 Critical, 0 Major, 5 Minor (DL-01 to DL-05).
Full record: `docs/uat_closure_2026-11-22.md`.
- **DL-01:** "1 day · 1 days" in the Decision Room (and "Shelf life 1 days" in the Scenario Lab) now use singular/plural (`ui.days`).
- **DL-02:** when the sidebar is collapsed (≤ 768 px, or collapsed by hand) the header holding the logo and toggle is opaque and the
  page starts below it, so the toggle no longer floats over scrolled content (CSS only).
- **DL-03:** page 07 filters show user-facing labels in business order (stockout Low → High; confidence High → Not needed (fully
  observed); risk High → Low). Stored values, filtering and counts are unchanged; the table shows the same labels, and the CSV keeps the stored codes.
- **DL-04:** the page 07 economic-impact filter has an explicit "Equal cost (REV = 0)" option and a reconciliation line
  (4,519 + 460 + 21 = 5,000). The selector moved to a wide slot so its selected label is no longer cut off. The drill-down no longer
  calls the raw policy cheaper when REV = 0.
- **DL-05:** page 10 shows the active versions from the served metadata (forecast-1.1, sim-1.1, with experiment IDs), the frozen
  forecast-1.0 base (whose Q50 forecast-1.1 reuses) and the superseded runs; the runs table has a version column. No record was renamed or removed.
- **DL-06 (new, found at retest):** primary-button labels ("Save manager decision", "Open in Decision Room") were slate on teal
  (contrast 2.0:1) because a global paragraph colour overrode them; now white (5.3:1).
- **Manager decisions:** records are validated before saving (clear message, nothing written if invalid); the Decision Room lists
  the decisions saved for the selected store-SKU (read from Neon, so they survive refresh); page 10 shows decision IDs and the
  `decision_history` events. Each save remains an append-only insert of a decision and its `created` event; there is still no
  update or withdraw action in the app.
- **Build indicator:** the sidebar and page 10 show the app version, Git commit, branch and process start time (`ldr.app.build`), so a
  tester can match the live app to a commit. Nothing in it comes from credentials.
- **Tests:** `tests/unit/test_app_product.py` and `tests/integration/test_app_uat_fixes.py` (23 tests).
- **Documentation:** `docs/resume_evidence_pack.md` still showed the sim-1.0 decision-risk counts (HIGH 2,688 · MEDIUM 873); corrected
  to the final sim-1.1 values (HIGH 2,689 · MEDIUM 872), with a note keeping the sim-1.0 figures. Historical records (`docs/results.md`,
  `docs/project_completion_audit.md`) are unchanged.

## 2026-11-15: Production load, final Streamlit acceptance and cleanup
- **Neon production:** the sim-1.1 / forecast-1.1 serving data is loaded and validated. Production holds 1,100,469 rows in 24 serving tables
  (the total the rehearsal predicted), migrations `001`–`003`, and `app_metadata` reports `sim-1.1` / `forecast-1.1`.
- **App (`c542daa`):** Decision Room note explaining why an override need not change the weekly outcome proportionally under the rolling
  policy; change chips below the displayed precision read "no material change"; consistent IBM Plex typography (theme font); cohort and
  training-file wording on pages 01 and 02. No research, methodology or result change. CI passed.
- **Final acceptance:** live Streamlit app with a verified live Neon connection; all 11 pages passed.
- **Test-data cleanup (owner-approved):** the three test manager decisions (`decision_id` 16, 17, 18) and their three `decision_history`
  rows were deleted. Both tables are now empty; no other table was touched.
- **Documentation:** status statements that still described the serving-data load as pending were brought up to date.

## 2026-11-14: Final phase (decision quantiles, rolling Newsvendor, simulation, business value)
Owner directive of 2026-11-14 (decisions D-032 to D-038, methodology §19). Phases 1–3 and forecast-1.0 are frozen and unchanged.
- **Baseline proof before any change:** forecast-1.0 rebuilt from the frozen procedure (86/86 model hashes, every metric and all display forecasts identical); the committed sim-1.0 artifacts reproduced exactly.
- **forecast-1.1 (EXP-5-20261114T122501-df3e48ad, clean):** direct LightGBM quantile models at the exact critical ratios Q20, Q33.3 (1/3), Q66.7 (2/3), Q80 for T+1…T+7, raw and recovered (56 models), same features, hyperparameters and training origins as forecast-1.0. The frozen Q50 is reused. Pinball loss and empirical coverage per quantile, horizon, pipeline and segment; crossing diagnostics.
- **sim-1.1 (EXP-7-20261114T122613-10116ddf, clean; supersedes EXP-7-20260930T222244-5788b2b7):** rolling daily Newsvendor at the exact quantiles; simulator dynamics unchanged; records the inventory position and order-up-to level of every decision. Normalized Total Cost = (Cu·lost + Co·spoilage)/demand, ΔNTC%, paired bootstrap over store-SKU series, order divergence, spoilage per unit of demand.
- **Results:** Regime B, 5,000 series: 95% interval above zero in 20/20 cells on both windows (ΔNTC% +8.6% to +33.8% external). Regime A known-demand reference, 120 series: above zero in 12/20 cells, contains zero in 8 (every cost ratio at a 1-day shelf life; Cu/Co = 4), below zero in none. Against sim-1.0, ΔNTC% moved by at most 0.54 pp on the primary grid and no verdict changed. See `docs/results_final_phase.md`.
- **Artifacts:** `business_value_grid.csv`, daily policy inputs for every decision day, reference daily trajectories, daily portfolio totals; `scripts/export_daily_trajectories.py` replays any cell exactly from committed inputs. Report tables and figures in `artifacts/reports/final_phase/`.
- **App:** new view 11 Ordering & Final Results (daily ordering ledger, business value, sensitivity grid, quantile check); pages 05, 06, 08, 09 use the normalized NTC and ΔNTC% wording; the day-by-day view follows the selected window.
- **Database:** additive migration `003_final_phase` (new nullable columns, three new tables). The production upgrade path was rehearsed on a local PostgreSQL (old schema and data plus a saved decision → migration 003 → reload: 18/18 validation checks, 16/16 live tests, user tables preserved). Migration 003 is **applied to the production Neon project** (`falling-sunset-49640331`, verified additive: existing data checksums and the 3 manager decisions unchanged). The serving-data load was pending a PostgreSQL connection at this point (`docs/deployment.md` §0a); it has since been completed (see 2026-11-15).
- **Ingestion:** `scripts/ingest_neon.py --upgrade` (atomic, row-level; writes only rows that differ; refuses to touch user tables or loaded Phase 1–3 tables; `--dry-run`). Rehearsed on a replica of production: 144,921 inserted, 283,166 updated, 672,382 untouched, zero writes to Phase 1–3 tables.
- **Tests:** quantile mapping, order rule, lead time, FEFO, expiry, lost sales, spoilage, rolling decisions, no look-ahead, pairing, NTC, ΔNTC%, bootstrap pairing; artifact integrity; a hash manifest guards the frozen Phase 1–3 artifacts.

## 2026-10-15: DemandLens display name and evidence pack
- Human-facing project name is now **DemandLens — Demand Recovery & Inventory Decision Intelligence** (README, Streamlit page title, logo and hero, report and documentation titles, application config, citation).
- Unchanged by design: repository `CharviAditaDas/latent-demand-recovery`, Python package `ldr`, experiment and cohort IDs, Neon project and table names, dataset names, research results and methodology. The committed PDFs keep their original title until regenerated.
- Added `docs/resume_evidence_pack.md`: every quantitative result from data through business value, traced to committed artifacts and cross-checked against Neon.

## 2026-10-05: Production data-source verification
- Traced the runtime path: the backend is Neon if and only if `DATABASE_URL` is found (env or Streamlit secrets); there is no silent fallback after a failure. The deployed app's "Offline" label was accurate, because the Cloud app had no `DATABASE_URL` secret.
- The sidebar status is now verified with a live query (`Repository.status()`: neon / neon_unreachable / artifacts) and explains the fallback.
- New tests: no admin credentials in app runtime code; offline and unreachable status; live status verified. Neon validation passes 18/18 (parity, role privileges).

## 2026-10-04: App redesign (decision-intelligence UI and data storytelling)
- New information architecture via `st.navigation`: **Story** (01–05), **Decision** (06–08), **Evidence** (09–10). Views live in `app/streamlit/views/`; `Home.py` remains the entry point.
- Design system in `ldr.app.ui`: colour tokens (raw = slate, recovered = teal, positive/uncertain/negative), Inter typography, KPI and raw→recovered comparison cards, CSS-only glossary tooltips, empty states, a responsive hero, and HTML chart headlines.
- `ldr.app.story` derives every headline and conclusion from the served results (no hard-coded research numbers).
- Pages: executive answer and research journey; censoring explainer; recovery confidence; forecast bias by horizon; signal→value chain; scenario heatmap with CI-based significance; evidence-flag portfolio with drill-down and a hand-off to the Decision Room; a ten-step Decision Room with saved manager decisions; methodology step cards; a provenance audit.
- QA fixes: line joins in rendered HTML, stray marker traces, Streamlit "magic" echo, axis automargins, a mobile-friendly heatmap and bar labels, and an auto-collapsing sidebar on phones.
- Data layer: reused Neon connection with one retry; cached summary queries. No change to research, methodology, schema or results.
- 112/112 tests pass, including the live Neon integration tests.

## 2026-10-01: Neon integration (owner authorization)
- Free-plan Neon project `latent-demand-recovery` (org "Bharat", aws-us-east-2, PostgreSQL 18.6); no other project touched.
- Migrations `001_init` and `002_app_role`. The least-privilege `ldr_app` role is created by SQL; owner credentials are used only for migrations and ingestion.
- 955,548 compact rows in 21 serving tables (about 160 MB); no raw hourly data.
- `scripts/validate_neon.py` passes 18/18 checks. 13/13 live integration tests pass: every page renders from Neon, and HITL overrides persist with decision history.
- Legacy registry record reported `clean = false`; superseded recovery run 1 marked via `artifacts/registry/supersessions.json`.
- App: in-process cache for static serving tables; deprecated `use_container_width` replaced.

## 2026-10-01: Build (owner master directive)

### Phase 0: integrity
- `.gitignore` rules anchored to the repo root; `src/ldr/data/` is now tracked (it was previously excluded by `data/`). `.claude/` is ignored.
- Strict provenance: a run is clean only if `git status` (including untracked, deleted and non-cache ignored files) is empty under code and config paths. Records now carry `scenario_id` and `assumptions_version`.
- Pinned dependencies (runtime / research / dev); Python ≥ 3.11; ruff; lightweight GitHub Actions CI.
- LICENSE: the unapproved licence claim was removed. Added `CITATION.md` (Wang et al.).
- Methodology v2, decision log v2 (owner resolutions plus flagged implementation choices D-021…D-029) and assumption register v2.

### Phases 1–3
- Dataset re-verified with clean provenance.
- Population profile: 24 s, peak 1.9 GB. Stock-status encoding verified; all 50,000 series complete.
- Decision evidence D-001/2/3/4/20/24; data-quality report and log.
- Frozen cohort **COH-5000-7f0b57bf**: all candidate sizes pass the predefined criteria, so the smallest (5,000) is chosen.

### Phase 4
- Three recovery methods; an empirical episode-library masking engine; normalized split-conformal intervals; ρ_DS on natural stockouts.
- Run 1 was superseded (Tobit likelihood bug). Run 2 selects the seasonal profile on validation.

### Phases 5–12
- Parallel raw vs recovered LightGBM direct 7-horizon quantile forecasting, with CR-level quantile models (D-021) and isotonic crossing correction.
- Newsvendor policy; vectorized FEFO simulator with invariant checks; Regime A (known demand, 4 censoring intensities) and Regime B (internal and external windows); NTC/REV with bootstrap CIs.
- Serving tables, Neon schema, migrations and COPY ingestion; a 10-page Streamlit decision-support app with a human-in-the-loop what-if simulator; Power BI exports; generated results report.

## 2026-09-26: Phase 0 and dataset acquisition
- Private repository, first methodology freeze (v1), assumption register, decision log, acquisition scripts, dataset manifest, ρ_DS specification and seed-policy proposal.
