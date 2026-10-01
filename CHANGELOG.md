# Changelog

All notable changes are recorded here. Dates are ISO-8601.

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
