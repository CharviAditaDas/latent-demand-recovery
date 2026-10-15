# Changelog

All notable changes are recorded here. Dates are ISO-8601.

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
