# DemandLens — Project Completion & Audit Report (pre-Streamlit verification)

| | |
|---|---|
| Repository | `CharviAditaDas/latent-demand-recovery` |
| Audited commit | `1a07bdaacd09fe1991b2dd2f0120fe7537c53341` (`origin/main`) |
| Audit date | 2026-11-14 (UTC; audit queries ran 22:56–23:30 UTC) |
| Production database | Neon org "Bharat" → project `latent-demand-recovery` (`falling-sunset-49640331`) → branch `main` → database `ldr` |
| Audit type | Evidence-based, read-only. Nothing in the repository, database, Streamlit app, secrets or git history was modified. The only files created are this document and `artifacts/audit/project_completion_audit.csv`. |

**Status legend:**

- 🟢 COMPLETED — VERIFIED
- 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING
- 🟠 PARTIALLY COMPLETED
- 🔴 NOT COMPLETED
- ⚪ OUT OF SCOPE

---

## 0. Executive conclusion

**Final question:** *"Is the project research/analysis pipeline complete and verified, with only application/Streamlit verification remaining?"*

**Answer: YES. The research/analysis pipeline is complete and was verified independently in this audit. Some non-blocking documentation and record-keeping items remain alongside the Streamlit work.**

Evidence for the research pipeline:

- All Phase 0–5 artifacts exist. The 22 frozen Phase 1–3 artifacts match their SHA-256 manifest and are unchanged in git since `42d73a7`.
- The cohort hash recomputes exactly from the committed members and configuration.
- Every headline number in the brief matches the committed artifacts:
  - recovery: 21.4% / +0.8% / 0.234;
  - forecasting: 33.1% → 33.2% WAPE, −9.7% → +0.8% WPE;
  - quantile validation: all ten values;
  - business value: 20/20, 20/20, 12/8/0 and the ranges;
  - the reference cell and every mechanism metric.
- The paired bootstrap was re-implemented independently and reproduces all 120 primary-grid confidence intervals bit-exactly.
- A separately written FEFO simulator replays all 40 Regime B cells and the committed daily reference trajectories exactly.
- The final-phase report (14 tables, 7 figures, the results document) and all 24 serving tables regenerate **byte-identically** from committed artifacts.
- The production Neon database holds exactly the committed serving data:
  - 24/24 row counts match;
  - 19/19 numeric-parity sums match;
  - experiment, model, scenario and cohort ID sets are identical;
  - Phase 1–3 tables show 0 updates and 0 deletes;
  - the 3 manager decisions are preserved.

The answer is not "only Streamlit remains" because these non-blocking items are also outstanding (§14):

- The committed `neon_validation.json` is stale (2026-10-04). README, CHANGELOG and `deployment.md` still describe the production load as "pending".
- `resume_evidence_pack.md` still quotes the superseded sim-1.0 numbers.
- Four implementation decisions carry an unresolved "owner review requested" flag.
- The live-Neon test run (16/16) and the final `validate_neon.py` PASS are reported by the owner but are not recorded in the repository.

None of these affects any research result. None is a reason to re-run Phases 1–5, and none blocks Streamlit verification.

**It is safe to proceed to Streamlit verification.**

---

## 1. Scope, method and evidence rules

**What was inspected:**

- the full tracked tree (258 files);
- git history and all remote branches;
- every methodology and results document;
- all JSON, CSV and Parquet result artifacts;
- the source code of the recovery, forecasting, policy, simulator, economics, database and app layers;
- the production Neon database, through the Neon API using SELECT-only SQL and catalog views.

**What was executed:**

- **Read-only recomputations on committed artifacts:**
  - the quantile-evaluation pivot;
  - completeness of the simulation grid;
  - NTC and ΔNTC% recomputed from their components;
  - an independent paired bootstrap;
  - an independent FEFO simulator replay;
  - the cohort-hash recomputation;
  - the frozen-hash verification;
  - order-up-to versus forecast alignment;
  - Q50 reuse;
  - Regime A eligibility.
- **Regeneration in a scratch clone** (never in the working tree) of `scripts/write_final_phase_report.py` and `scripts/package_results.py`. The outputs were diffed against the committed files.
- **The offline test suite and lint** in a scratch clone, using a virtual environment with the pinned `requirements-dev.txt` (Python 3.13.18; CI uses 3.11).
- **Neon read-only checks:** `schema_migrations`, `information_schema`, `pg_constraint`, `pg_indexes`, exact `count(*)`, column sums, ID-set hashes, role privileges (`has_table_privilege`), `pg_stat_user_tables` and HITL rows.

**What was deliberately NOT executed:**

- `python scripts/validate_neon.py`. It overwrites the tracked `artifacts/reports/neon_validation.json`, and its write probes advance a sequence even when rolled back. Its 15 read-only checks were reproduced manually. Its 3 write-denial probes were replaced by privilege-catalog checks.
- `LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py`. `test_hitl_override_persists_with_history` inserts and then deletes a row in production `manager_decisions`.
- Model training (`run_recovery.py`, `run_forecasting.py`, `run_quantile_extension.py`) and `run_simulation.py`. These would need the raw dataset or would overwrite frozen artifacts, and the audit could verify results without them.
- `scripts/export_daily_trajectories.py` in the working tree. The equivalent replay was done in memory with an independent simulator.

**Environment notes:**

- The session started on branch `claude/charming-hopper-1ula16`, whose HEAD is `1a07bda`, identical to `main`.
- The local `origin/main` tracking ref was stale (`42d73a7`) until a `git fetch`. That fetch is the only git operation performed, and it updated a remote-tracking ref only.
- The session's environment variables `NEON_DATABASE_URL` and `NEON_ADMIN_DATABASE_URL` point to an **unrelated** Neon database (`bfpa`). They were not used.

---

## 2. Repository and git state

| Item | Finding | Status |
|---|---|---|
| Current commit | `1a07bdaacd09fe1991b2dd2f0120fe7537c53341`, "feat(db): atomic row-level upgrade for production; migration 003 applied to Neon" (2026-11-14 22:11:58 UTC) | 🟢 |
| `origin/main` | `1a07bda` (after fetch) | 🟢 |
| Working tree | clean (`git status --porcelain` empty) | 🟢 |
| Final Phase 4–5 work on `main` | yes. These commits are all ancestors of `main`: `36766d2` (final-phase code), `43080c9` (forecast-1.1 results), `ff262a1` (app/db), `ca49d4b` (sim-1.1 results), `d2dc103` (report), `bd6d0a2` (view 11 wording), `1a07bda` (upgrade path) | 🟢 |
| Unmerged branches with required work | none. The remote branches `claude/beautiful-dijkstra-20sca8` (`fdafc77`), `claude/practical-bohr-iqan3x` (`bd6d0a2`) and `claude/gallant-mendel-jfqsod` (`1a07bda`) are all ancestors of `main` | 🟢 |
| Committed secrets | none. Only placeholder URLs in `.env.example` | 🟢 |
| Superseded sim-1.0 state | preserved in git at `42d73a7` (documented in `supersessions.json`) | 🟢 |

**Important commits:**

| Commit | Content |
|---|---|
| `3b17426` | Phase 0 freeze |
| `0c7c2af` | methodology v2 |
| `2a28ad4` | cohort |
| `08910da` / `be60253` / `9489243` | recovery and the Tobit fix |
| `0592d46` | forecast-1.0 |
| `736cbcc` | sim-1.0 (superseded) |
| `258e9a2` | Neon |
| `41ce806` / `333e9a3` | app redesign |
| `42d73a7` | pre-final-phase baseline |
| `36766d2` … `1a07bda` | final phase |

### 2.1 Catalogue of project assets

| Class | Items (all tracked) |
|---|---|
| Source code | `src/ldr/` with these packages: `data` (acquisition, cube, profiling, splits), `cohort` (selection, tiers), `recovery` (methods, masking, conformal, engine, features, checkpoints), `forecasting` (features, models, divergence), `inventory/policy`, `simulation` (simulator, outputs), `economics/value`, `evaluation` (metrics, decoupling), `experiments/registry`, `database` (connection, migrate, ingest, validate), `app` (data, story, ui, whatif), `utils` |
| Scripts (17) | `download_dataset`, `verify_dataset`, `profile_dataset`, `write_population_evidence`, `build_cohort`, `run_recovery`, `run_forecasting`, `run_quantile_extension`, `run_simulation`, `package_results`, `export_powerbi`, `write_results_report`, `write_final_phase_report`, `export_daily_trajectories`, `create_app_role`, `ingest_neon`, `validate_neon` |
| Tests | 16 test modules, 179 collected tests (§11) |
| Configs | `configs/{application,cohort,data,forecasting,recovery,scenarios,simulation}.yaml` |
| DB migrations | `db/migrations/001_init.sql`, `002_app_role.sql`, `003_final_phase.sql` |
| Streamlit | `app/streamlit/Home.py`, 11 views (`01`–`11`), assets |
| Data and cohort artifacts | `artifacts/manifests/` (dataset manifest, frozen Phase 1–3 hash manifest), `artifacts/cohort/` (6 files), `artifacts/reports/profiling/`, `artifacts/reports/data_quality/` |
| Recovery artifacts | `artifacts/recovery/` (report, selection, daily recovery, series recovery), `artifacts/model_checkpoints/recovery/` (seasonal profiles, Tobit, GBM, conformal) |
| Forecast artifacts | `forecast_report.json`, `forecast_display.parquet` (forecast-1.0); `quantile_extension_report.json`, `quantile_extension_eval.csv`, `newsvendor_quantiles_display.parquet`, `newsvendor_quantiles_h1.parquet` (forecast-1.1) |
| Simulation artifacts | `business_value_grid.csv`, `scenario_results.csv`, `segment_results.csv`, `series_results_L1.parquet`, `daily_portfolio.csv`, `whatif_inputs.parquet`, `daily_orders_reference.parquet`, `decisions.parquet`, `simulation_report.json` |
| Serving tables | `artifacts/app/*.parquet` (24 tables mirrored in Neon) |
| Reports | `artifacts/reports/final_phase/` (14 tables, 7 figures, `final_phase_summary.json`), `final_results.json` (sim-1.0, stale), `neon_validation.json` (2026-10-04, stale) |
| Registry | `artifacts/registry/experiments.jsonl` (10 records), `supersessions.json` (2 supersessions) |
| Power BI | `artifacts/powerbi/` (8 CSV), `docs/powerbi.md` |
| Documentation | `README.md`, `CHANGELOG.md`, `CITATION.md`; `docs/` (research problem and questions, methodology, decision log, assumption register, experiment protocol and registry, validation rules, computation policy, dataset manifest spec, data dictionary, architecture, deployment, reproducibility, research log, results, results_final_phase, results_to_model_testing (+PDF), professor_results_summary (+PDF), resume_evidence_pack, decision evidence D-001/2/3/4/5/20/24, decoupling-score spec) |

---

## 3. Master audit table

| ID | Phase / Component | Requirement | Expected Output | Actual Output | Evidence | Validation | Status | Outstanding Action |
|---|---|---|---|---|---|---|---|---|
| P0-01 | Phase 0 / Research questions | Frozen primary RQ and secondary RQs | Frozen RQ document | 1 primary + RQ1–RQ5 (v1 2026-09-26 and v2 2026-10-01); no 'RQ6' label exists | docs/research_questions.md; methodology §1 | Wording compared across git versions | 🟢 COMPLETED — VERIFIED | None |
| P0-02 | Phase 0 / Frozen methodology | Methodology v2 + final-phase addendum | docs/methodology.md | v2 (2026-10-01) + §19 (2026-11-14) with explicit supersessions | docs/methodology.md | Implementation compared with §2–§19 | 🟢 COMPLETED — VERIFIED | None |
| P0-03 | Phase 0 / Decision log / assumption register | Every decision recorded with status | D-001…D-038; A-001…A-025 | Present; D-021, D-022, D-035, D-036 flagged 'Owner review requested' with no recorded resolution | docs/decision_log.md; docs/assumption_register.md | Read | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Owner to confirm D-022, D-035, D-036 and close D-021 (superseded by D-032) |
| P0-04 | Phase 0 / Experiment registry and provenance | Append-only registry; clean runs | Registry + supersessions | 10 records; all result runs clean; legacy EXP-1 not clean (documented); 2 supersessions | artifacts/registry/; Neon experiment_runs | Registry = parquet = Neon ID sets | 🟢 COMPLETED — VERIFIED | None |
| P1-01 | Phase 1 / Dataset acquisition and verification | Pinned revision, SHA-256, row counts | dataset_manifest.json | train 4,500,000 / eval 350,000 rows; SHA-256 match; rev 01a4be63… | artifacts/manifests/dataset_manifest.json | Manifest flags; frozen hash 22/22 match | 🟢 COMPLETED — VERIFIED | None |
| P1-02 | Phase 1 / Data quality | Duplicates, malformed, nulls, domain, consistency | DQ report and log | 11 checks, 0 defects; 2 anomalies retained and documented (17,373 discount≤0; 831,726 partial-hour stockouts) | artifacts/reports/data_quality/ | Read (hash-protected) | 🟢 COMPLETED — VERIFIED | None |
| P1-03 | Phase 1 / Population profiling | 50,000 series profiled; TRAIN-only tier inputs | profiling outputs | profile.json, per_date.csv, series_summary.parquet; 18 cities / 898 stores / 865 products | artifacts/reports/profiling/ | Hash-protected; values cross-checked | 🟢 COMPLETED — VERIFIED | None |
| P1-04 | Phase 1 / Temporal split | 56/14/20 + 7 external days | Split definition | Train 03-28→05-22 (0–55); Val 05-23→06-05 (56–69); Internal 06-06→06-25 (70–89); External 06-26→07-02 (90–96) | profile.json 'split'; src/ldr/data/splits.py; D-001 evidence | Dates recomputed from code = artifact | 🟢 COMPLETED — VERIFIED | None |
| P1-05 | Phase 1 / Frozen cohort | 5,000 store-SKU series, automated, seeded | COH-5000 cohort | COH-5000-7f0b57bf; 5,000 unique members; seed 1000; smallest passing n of {5k,7k,9k} | artifacts/cohort/; Neon cohorts | Cohort hash recomputed = committed; DB row identical | 🟢 COMPLETED — VERIFIED | None |
| P1-06 | Phase 1 / Representativeness | SMD ≤ 0.10, TVD ≤ 0.05, CV ≤ 2%, cell ≥ 30, memory ≤ 2.5 GB | Pass on all criteria | max\|SMD\| 0.0069; max TVD 0.0087; CV ≤ 0.26%; min cell 68; 0.346 GB | representativeness.json; size_selection.json | Read | 🟢 COMPLETED — VERIFIED | None |
| P1-07 | Phase 1 / Leakage controls | TRAIN-only tiers; holdout not used for selection; truncated features | Leakage-safe design | statistics_window = TRAIN 0–55; perturbation tests | cohort_manifest config; tests/leakage | 7/7 leakage tests passed | 🟢 COMPLETED — VERIFIED | None |
| P2-01 | Phase 2 / Recovery methods | Seasonal profile, Tobit, LightGBM fitted on TRAIN only | 3 fitted methods + checkpoints | 3 methods; Tobit converged (131 iterations); GBM 400 rounds on in-stock TRAIN hours | src/ldr/recovery; artifacts/model_checkpoints/recovery | 8 unit tests passed; checkpoints hash-protected | 🟢 COMPLETED — VERIFIED | None |
| P2-02 | Phase 2 / Controlled masking | Empirical episodes; 5 validation reps (2000–2004); test seed 3000 | Masking evaluation | 167,204 library episodes, 572 strata; 92,695 validation and 25,275 test masked days | recovery_report.json | Read | 🟢 COMPLETED — VERIFIED | None |
| P2-03 | Phase 2 / Selection and freeze | Lowest validation daily WAPE, frozen before test | selection.json | seasonal_profile (val WAPE 19.6% vs GBM 56.1%, Tobit 72.5%) | artifacts/recovery/selection.json; scripts/run_recovery.py l.116–133 | Code order: selection written before test masking; test passes | 🟢 COMPLETED — VERIFIED | None |
| P2-04 | Phase 2 / Recovery test results | SP 21.4%/+0.8%/0.234; Tobit 74.9%/+59.2%; GBM 53.4%/+46.2% | Reported values | SP 21.45%/+0.77%/0.2338; Tobit 74.92%/+59.17%; GBM 53.44%/+46.15% | recovery_report.json internal_test.daily | Exact match | 🟢 COMPLETED — VERIFIED | None |
| P2-05 | Phase 2 / ρ_DS and conformal | Source-faithful ρ_DS; 90% conformal on validation | Decoupling and intervals | ρ_DS raw −0.559 → SP −0.026; SP 90% PI coverage 87.0% | recovery_report.json | Read; under-coverage is a reported finding | 🟢 COMPLETED — VERIFIED | None |
| P2-06 | Phase 2 / Superseded run handling | Bug-fixed rerun documented and excluded | Supersession record | EXP-4 run 1 superseded (Tobit likelihood); not used | artifacts/registry/supersessions.json | Read | 🟢 COMPLETED — VERIFIED | None |
| P3-01 | Phase 3 / Forecast models (forecast-1.0) | Direct LightGBM, T+1…T+7 × Q10/25/50/75/90 × 2 pipelines; fixed hyperparameters | 70 grid models (+16 D-021 CR models) | 86 models with hashes (43 per pipeline) | forecast_report.json; Neon model_versions | Counted; DB = artifact | 🟢 COMPLETED — VERIFIED | None |
| P3-02 | Phase 3 / Forecast evaluation | External raw 33.1%/−9.7%/0.393; recovered 33.2%/+0.8%/0.394 | Reported values | raw 33.11%/−9.71%/0.3931; recovered 33.18%/+0.78%/0.3940; internal WAPE 33.9%→34.4%; validation 32.8%→34.1% | forecast_report.json | Exact match | 🟢 COMPLETED — VERIFIED | None |
| P3-03 | Phase 3 / Forecast divergence | ≈60% of next-day forecasts change materially | Divergence share | h=1: 61.6% (internal-test origins), 60.4% (external origin 89) | forecast_report.json; forecast_display.parquet | Recomputed from forecast_display | 🟢 COMPLETED — VERIFIED | None |
| P3-04 | Phase 3 / Phase 3 output parity | Frozen Phase 3 unchanged and reproducible | Bit-identical outputs | 700,000 display forecasts bit-identical on rebuild; dev WAPE identical; Phase 3 files unchanged since 42d73a7 | quantile_extension_report.json consistency_checks; frozen_phase1_3.json; git diff | Hashes re-verified; git diff empty | 🟢 COMPLETED — VERIFIED | None |
| P3-05 | Phase 3 / 86/86 model-hash rebuild claim | Model-level hash parity | Recorded 86/86 match | Claimed in CHANGELOG; the registered run used source='cache'; only 8/8 Q20/Q80 h1–2 hash identities are recorded | CHANGELOG.md; quantile_extension_report.json | Not re-run (needs dataset and training) | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Optional: commit the rebuild log, or accept display-value parity |
| P4-01 | Phase 4 / Decision-quantile models (forecast-1.1) | 4 new quantiles × 7 horizons × 2 pipelines = 56 | 56 models | 56 final-fit models (+35 dev-fit per pipeline); 8 (Q20/Q80, h1–2) bit-identical to forecast-1.0 by seed design | quantile_extension_report.json; Neon model_versions (56 forecast-1.1) | Counted | 🟢 COMPLETED — VERIFIED | None |
| P4-02 | Phase 4 / Same framework | Same 28 features, hyperparameters, origins, seed scheme; no tuning or early stopping | Identical framework | Hyperparameters equal forecast-1.0; no early stopping | report; tests/integration/test_final_phase_artifacts.py | Test passed | 🟢 COMPLETED — VERIFIED | None |
| P4-03 | Phase 4 / Q50 reuse; no interpolation | Q50 = frozen forecast-1.0 median | Exact reuse | Decision Q50 = frozen Q50 (10,000 h1 rows; 70,000 seven-horizon rows; max diff 0.0) | newsvendor_quantiles_*.parquet vs forecast_display.parquet | Independent comparison | 🟢 COMPLETED — VERIFIED | None |
| P4-04 | Phase 4 / Non-crossing handling | Minimum-change projection; small adjustments | ≤ 6.4% adjusted | Final fit ≤ 6.42% (raw h1), mean \|adj\| ≤ 0.0006; dev fit up to 9.3%; all 135,000 decision rows ordered and ≥ 0 | report crossing; t4 | Ordering verified on all decision rows | 🟢 COMPLETED — VERIFIED | None (wording: 6.4% applies to the final fit) |
| P4-05 | Phase 4 / No leakage | No training target later than day 69 | Leakage audit | max training target day: final 69, dev 55 (both pipelines) | report leakage_audit | Read; leakage tests pass | 🟢 COMPLETED — VERIFIED | None |
| P4-06 | Phase 4 / Quantile validation | Pinball and coverage for every quantile, horizon, pipeline, segment | Evaluation table | 736 rows; all ten reported pooled values match | quantile_extension_eval.csv; Neon quantile_eval | Re-pivoted; DB parity | 🟢 COMPLETED — VERIFIED | None |
| P4-07 | Phase 4 / Newsvendor mapping | Cu/Co 0.25/0.5/1/2/4 → Q20/Q33.3/Q50/Q66.7/Q80 at exact CR | Exact mapping | CR = Cu/(Cu+Co) exactly; other ratios rejected in code | src/ldr/inventory/policy.py; grid; t1 | Grid check (max error 0.0) | 🟢 COMPLETED — VERIFIED | None |
| P5-01 | Phase 5 / Rolling daily ordering | New order every day from the T+1 forecast of that day's origin | Rolling decisions | Order-up-to(day t) = h1 forecast from origin t, all 5 ratios × 2 pipelines (max diff 0.0) | whatif_inputs.parquet vs newsvendor_quantiles_h1.parquet | Independent join | 🟢 COMPLETED — VERIFIED | None |
| P5-02 | Phase 5 / Simulator dynamics | L=1, FEFO, S∈{1,3,5,7}, 7-day burn-in, zero start, Order=max(0,Q*−IP) | Frozen §13/§19.3 dynamics | Receive → FEFO sale → end-of-day expiry → record → order | src/ldr/simulation/simulator.py; src/ldr/inventory/policy.py | Independent simulator reproduced 40 Regime B NTC values (≤1e-16) and reference trajectories (≤1e-6) | 🟢 COMPLETED — VERIFIED | None |
| P5-03 | Phase 5 / Regime B grid | 2×5×4 = 40 cells per window; 5,000 series | Complete grid | Internal and external: 20 paired rows each (40 cells each); no missing or duplicate combinations | business_value_grid.csv | Completeness and duplicates checked | 🟢 COMPLETED — VERIFIED | None |
| P5-04 | Phase 5 / Regime A grid | 40 cells on the known-demand subset | Complete grid | 120 fully observable series; NONE + LOW/MEDIUM/HIGH, 20 paired rows each | grid; simulation_report.json | Eligibility confirmed (0 censored days 70–89; 33.5% vs 44.8% prior) | 🟢 COMPLETED — VERIFIED | None |
| P5-05 | Phase 5 / NTC and ΔNTC% | NTC=(Cu·Lost+Co·Spoil)/Demand; ΔNTC%=(raw−rec)/raw×100 | Metric values | All 240 rows consistent with components | grid | Recomputed (≤6e-14) | 🟢 COMPLETED — VERIFIED | None |
| P5-06 | Phase 5 / Secondary metrics | Lost-sales rate, fill rate, spoilage, exposure, order divergence | Mechanism metrics | Present for every cell (t5, t9a–c) | grid; tables | Reference cell matched | 🟢 COMPLETED — VERIFIED | None |
| P5-07 | Phase 5 / Paired bootstrap | Series resampling, paired, 1,000 replicates, seed 7000, percentile 95% | CIs per cell | Implemented; all 120 L=1 CIs reproduced bit-exactly | src/ldr/economics/value.py; series_results_L1.parquet | Independent implementation: 0 verdict mismatches | 🟢 COMPLETED — VERIFIED | None |
| P5-08 | Phase 5 / Headline business-value results | B ext 20/20 (+8.6…+33.8); B int 20/20 (+11.0…+38.2); A 12/8/0 (−1.3…+19.6) | Reported values | Exactly as expected | grid; t8 | Verified | 🟢 COMPLETED — VERIFIED | None |
| P5-09 | Phase 5 / Reference cell | Cu/Co=1, S=3, external | NTC 0.2525→0.1871; +25.9% [24.6, 27.1] | Matches; LSR 25.2→18.6%; fill 74.8→81.4%; spoilage/demand 0.09→0.16%; exposure 0.094→0.140; orders +9.0%; 47.7% material | grid row B-external-NONE-R1.0-S3-L1 | Verified | 🟢 COMPLETED — VERIFIED | None |
| P5-10 | Phase 5 / Lead-time-2 sensitivity | Secondary, outside the primary grid | L=2 rows | 120 L=2 rows present and labelled secondary | grid; D-036 | Present | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Owner review of D-036 |
| P5-11 | Phase 5 / Daily ordering artifacts (D-038) | Daily inputs, portfolio totals, reference trajectories, replay script | Committed daily artifacts | Committed; full ~73 MB Regime B set regenerable; Regime A daily trajectories not replayable from committed inputs (totals are committed) | whatif_inputs.parquet; daily_portfolio.csv; daily_orders_reference.parquet; scripts/export_daily_trajectories.py | Replay verified independently | 🟢 COMPLETED — VERIFIED | None required by D-038 |
| FIN-01 | Final integration / Final-phase report | 14 tables, 7 figures, results document from artifacts | Report set | 14 CSV tables, 7 PNG figures, docs/results_final_phase.md | artifacts/reports/final_phase/; docs/results_final_phase.md | Regenerated in a clone: byte-identical (only summary timestamp differs) | 🟢 COMPLETED — VERIFIED | None |
| FIN-02 | Final integration / Serving-table packaging | artifacts/app/*.parquet from research artifacts | 24 serving tables | 24 tables | scripts/package_results.py | Regenerated in a clone: byte-identical | 🟢 COMPLETED — VERIFIED | None |
| FIN-03 | Final integration / Reproducibility | Seeds, configs, registry, scripts, cohort, split | Reproducible chain | All seeds fixed and recorded; scripts committed; raw data public and pinned | README Reproduce; registry | Report, packaging, replay and bootstrap regenerated exactly; training not re-run | 🟢 COMPLETED — VERIFIED | None |
| FIN-04 | Final integration / Configuration files | Configs reflect frozen decisions | Consistent configs | forecasting.yaml still has 'null # OPEN D-013/D-005' placeholders; real values live in code | configs/forecasting.yaml | Read | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Optional: annotate or close stale OPEN placeholders |
| FIN-05 | Documentation / README status | Accurate status table | Current status | Row 10: sim-1.1 tables 'await owner go-ahead' (contradicted by live Neon); row 11: Cloud deploy pending | README.md | Compared with Neon | 🟠 PARTIALLY COMPLETED | Update rows 10–11 (after Streamlit verification) |
| FIN-06 | Documentation / CHANGELOG and deployment.md | Record the production load and validation | Current deployment record | Both still say serving-data load 'pending'; deployment §0 lists 13/13 live tests and migrations 001–002 | CHANGELOG.md; docs/deployment.md | Compared with Neon | 🟠 PARTIALLY COMPLETED | Record the production load (date, counts) and final validation |
| FIN-07 | Documentation / Committed Neon validation report | Post-upgrade validate output committed | Current neon_validation.json | File dated 2026-10-04 (migrations 001–002, experiment_runs 8, model_versions 89, whatif_inputs 70,000) | artifacts/reports/neon_validation.json | Compared with live Neon | 🔴 NOT COMPLETED | Owner: run scripts/validate_neon.py and commit the refreshed JSON |
| FIN-08 | Documentation / results.md | Current or clearly superseded summary | Banner or update | Banner marks RQ4–RQ5 as sim-1.0; values differ slightly from sim-1.1; DRI counts differ by 1 series | docs/results.md | Compared | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Optional: regenerate, or keep with the banner |
| FIN-09 | Documentation / resume_evidence_pack.md | Verified evidence pack | sim-1.1 values | sim-1.0 values without a banner (+8.7…+33.7%, +38.1%, 39.3–56.9%, 8 registry records); Regime A called 'causal test'; cites stale final_results.json | docs/resume_evidence_pack.md | Compared | 🔴 NOT COMPLETED | Update to sim-1.1 numbers and the Regime A reference framing, or add a superseded banner |
| FIN-10 | Documentation / Professor summary and results-to-model-testing (+PDFs) | Final summary for the supervisor | Covers all phases | Scoped 'through model testing'; states decisions/value are 'the next stage' | docs/professor_results_summary.md(.pdf); docs/results_to_model_testing.md(.pdf) | Read | 🟠 PARTIALLY COMPLETED | Add final-phase results if used as final deliverables |
| FIN-11 | Documentation / final_results.json | Current machine-readable summary | sim-1.1 or marked superseded | Stale sim-1.0 (2026-09-30); final_phase_summary.json is current | artifacts/reports/final_results.json | Compared | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Mark superseded or regenerate |
| FIN-12 | Final integration / Power BI exports | Refreshed exports | Exports from sim-1.1 | 8 CSV files changed in final-phase commits | artifacts/powerbi/ | Not independently audited | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Optional verification |
| ST-01 | Streamlit / Pages | Router + views incl. page 11 | 11 views | Views 01–11 exist; Home.py registers view 11 under Evidence | app/streamlit/ | Read | 🟢 COMPLETED — VERIFIED | None |
| ST-02 | Streamlit / Final-phase page updates | Pages 05/06/08/09 updated; 11 new | Updated views | git diff 42d73a7..1a07bda: 05 (36 lines), 06 (6), 08 (9), 09 (10), 11 (+277), Home (+1) | git | Read | 🟢 COMPLETED — VERIFIED | None |
| ST-03 | Streamlit / Data contract with Neon | Views read tables that exist with expected columns | No runtime mismatch | View 11 reads quantile_eval, forecast_quantile_extension, scenario_value, simulation_runs, whatif_inputs (r025…r4), scenarios, store_skus, app_metadata; 24/24 Neon column sets = parquet | src/ldr/app/data.py; whatif.py; Neon information_schema | Column-set comparison | 🟢 COMPLETED — VERIFIED | None |
| ST-04 | Streamlit / Offline render | All pages render without exception | 12/12 | 12/12 AppTest renders pass (offline backend) | tests/integration/test_app_pages.py | Run in this audit | 🟢 COMPLETED — VERIFIED | None |
| ST-05 | Streamlit / Live Neon render and HITL | 16 live tests pass | 16/16 recorded | Owner-reported 16 passed in 40.63 s; not recorded in the repository; not re-run (HITL test writes to production) | tests/integration/test_neon.py | Not re-run | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Re-run during Streamlit verification and keep the output |
| ST-06 | Streamlit / Cloud deployment of 1a07bda | App on Streamlit Cloud reads Neon sim-1.1 | Verified deployment | No repository evidence of deployment, reboot or secrets; README says 'Cloud deploy needs owner sign-in' | README.md; docs/deployment.md §2 | Cannot verify from this session | 🔴 NOT COMPLETED | Deploy/reboot from main; verify sidebar 'Live data: Neon'; walk all 11 views |
| ST-07 | Streamlit / Real-browser UI check | Visual verification | Browser check | No Playwright/browser tests in the repository; only headless AppTest | tests/ | — | 🔴 NOT COMPLETED | Part of Streamlit verification |
| DB-01 | Database / Correct target | Bharat → latent-demand-recovery → falling-sunset-49640331 → ldr | Confirmed target | Confirmed (owner Bharat, aws-us-east-2, PostgreSQL 18) | Neon API describe_project | Read-only | 🟢 COMPLETED — VERIFIED | None |
| DB-02 | Database / Migrations | 001, 002, 003 applied | schema_migrations | 001/002 on 2026-10-01; 003 on 2026-11-14 22:09:58 UTC | schema_migrations | SELECT | 🟢 COMPLETED — VERIFIED | None |
| DB-03 | Database / Schema, constraints, indexes | Required tables, valid constraints, indexes | Complete schema | 28 tables; constraints p28/f20/c22/u1, 0 not validated; 36 indexes | pg_catalog | SELECT | 🟢 COMPLETED — VERIFIED | None |
| DB-04 | Database / Row counts | Equal to artifacts | 24/24 | 24/24 equal; serving total 1,100,469 (recovery_results 485,000; forecast_results 70,000; forecast_quantile_extension 70,000; simulation_daily 9,120; quantile_eval 736; whatif_inputs 135,000; portfolio_indicators 5,000; model_versions 145; experiment_runs 10) | exact count(*) vs parquet | Recomputed | 🟢 COMPLETED — VERIFIED | None |
| DB-05 | Database / Numeric parity | 19 column sums equal artifacts | 19/19 | 19/19 within 1e-5 relative; non-null counts identical | SQL sums vs parquet | Recomputed | 🟢 COMPLETED — VERIFIED | None |
| DB-06 | Database / Identity sets | Cohort, experiments, models, scenarios | Identical sets | Identical (md5 of sorted IDs equal; cohort row equal) | SQL vs parquet | Recomputed | 🟢 COMPLETED — VERIFIED | None |
| DB-07 | Database / Nulls, NA semantics, no raw tables | 0 unexpected nulls; NA preserved; no hourly tables | Pass | 0 / 0 / none; largest table 485,000 rows | SQL | Recomputed | 🟢 COMPLETED — VERIFIED | None |
| DB-08 | Database / Least privilege | ldr_app read-only plus HITL writes | Restricted role | ldr_app not superuser; no UPDATE/DELETE/TRUNCATE/CREATE on serving; INSERT on HITL tables | has_table_privilege / has_schema_privilege | Catalog check (deny probes not executed) | 🟢 COMPLETED — VERIFIED | None |
| DB-09 | Database / Phase 1–3 preservation | No writes to frozen tables | 0 updates / 0 deletes | 0 updates and 0 deletes on all 10 Phase 1–3 tables; last analyze 2026-10-01 | pg_stat_user_tables | SELECT | 🟢 COMPLETED — VERIFIED | None |
| DB-10 | Database / Upgrade ingestion | 144,921 ins / 283,166 upd / 0 del / 672,382 unchanged | Recorded counts | Counters reconcile exactly to 2 × (144,921 ins; 283,166 upd); 0 deletes; 144,921+283,166+672,382 = 1,100,469 | pg_stat_user_tables; commit 1a07bda | Arithmetic reconciliation (dry-run + committed run) | 🟢 COMPLETED — VERIFIED | None |
| DB-11 | Database / HITL data preserved | manager_decisions 3; decision_history 3 | 3 / 3 | ids 16/17/18 (2026-10-05, 2026-10-28), one 'created' history row each | SQL | SELECT | 🟢 COMPLETED — VERIFIED | None |
| DB-12 | Database / App metadata | sim-1.1 metadata | Current metadata | 16 keys incl. sim-1.1, forecast-1.1, experiment IDs, NTC definition, bootstrap 1000 | app_metadata | SELECT | 🟢 COMPLETED — VERIFIED | None |
| DB-13 | Database / validate_neon.py OVERALL PASS (final state) | 18/18 checks recorded | Committed report | Owner-reported PASS; committed JSON is stale; the read-only checks re-verified (all pass); 3 write probes replaced by privilege checks | artifacts/reports/neon_validation.json; this audit | Partially re-verified | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | See FIN-07 |
| T-01 | Testing / Offline test suite | All tests pass | 0 failures | 179 collected: 160 passed, 19 skipped (16 live Neon + 3 scratch DB), 0 failed (9.6 s) | pytest (scratch clone, pinned deps, Python 3.13) | Run in this audit | 🟢 COMPLETED — VERIFIED | None |
| T-02 | Testing / CI subset | pytest -m 'not dataset' | 0 failures | 159 passed, 19 skipped, 1 deselected | pytest | Run in this audit | 🟢 COMPLETED — VERIFIED | None |
| T-03 | Testing / Lint | ruff check src scripts tests app | Clean | All checks passed | ruff | Run in this audit | 🟢 COMPLETED — VERIFIED | None |
| T-04 | Testing / Scratch-DB upgrade tests | 3 tests against a throwaway database | 3 passed | Skipped (no LDR_SCRATCH_DATABASE_URL); rehearsal reported in commit message | tests/integration/test_upgrade.py | Not run | 🟡 IMPLEMENTED — VALIDATION/REVIEW REMAINING | Optional: run against a throwaway PostgreSQL |
| T-05 | Testing / Simulation invariant tests | Order rule, FEFO, expiry, lead time, no look-ahead, pairing, NTC, bootstrap | Pass | 56 simulation tests pass | tests/simulation/ | Run in this audit | 🟢 COMPLETED — VERIFIED | None |
| OOS-01 | Out of scope / Monetary savings | No prices or costs in data | — | Not computed (by design) | methodology §16/§19.5; A-014 | — | ⚪ OUT OF SCOPE | None |
| OOS-02 | Out of scope / Perfect-information benchmark | Owner decision D-028 | — | Not implemented (by design) | decision_log D-028 | — | ⚪ OUT OF SCOPE | None |
| OOS-03 | Out of scope / Closed-loop simulation | Limitation L-3 | — | Open-loop by design | methodology §13, §18 | — | ⚪ OUT OF SCOPE | None |
| OOS-04 | Out of scope / Separate L=0 simulation | D-022 equivalence to L=1 | — | Not simulated (by design) | decision_log D-022 | — | ⚪ OUT OF SCOPE | None |
| OOS-05 | Out of scope / Hyperparameter tuning / early stopping | Fixed hyperparameters (D-013) | — | None performed (by design) | methodology §11, §19.1 | — | ⚪ OUT OF SCOPE | None |
| OOS-06 | Out of scope / Multiple-testing correction | Grid is a predefined sensitivity analysis (D-037) | — | Not applied (by design) | methodology §19.6 | — | ⚪ OUT OF SCOPE | None |
| OOS-07 | Out of scope / Raw hourly data in Neon | Compact serving tables only | — | Not loaded (by design) | docs/deployment.md | Verified: no hourly tables | ⚪ OUT OF SCOPE | None |

**Completion count:** 77 in-scope components (out-of-scope rows excluded): 60 🟢, 10 🟡, 3 🟠, 4 🔴. Unweighted share verified complete = 60/77 = 78%. Research/analysis and database-content components (Phases 0–5, report, packaging, reproducibility, database) are 52/56 🟢; every non-green item in that group is a governance or record-keeping item, not a result.

---

## 4. Phase-by-phase audit (A–N)

### PHASE 0 — Research questions, problem definition, experimental design

| | |
|---|---|
| A. Objective | Freeze the questions, evidence chain, methodology, assumptions and decision governance before any modelling. |
| B. Inputs | Owner directives of 2026-09-26, 2026-10-01 and 2026-11-14; dataset card. |
| C. Methodology | Frozen RQs; methodology v2 with final-phase addendum §19; decision log D-001…D-038; assumption register A-001…A-025; append-only experiment registry with provenance ("clean" runs only). |
| D. Required outputs | `docs/research_questions.md`, `docs/methodology.md`, `docs/decision_log.md`, `docs/assumption_register.md`, `docs/experiment_protocol.md`, registry. |
| E. Implementation | All present. `ldr.experiments.registry` writes provenance (dataset revision/checksum, cohort hash, config hash, seeds, versions, commit, clean flag). |
| F. Execution | 10 registry records. Every result-bearing run is `clean = true`; only the legacy 2026-09-26 dataset check is `clean = false`, which is documented. |
| G. Validation | Registry IDs = `artifacts/app/experiment_runs.parquet` = Neon `experiment_runs` (identical sets). |
| H. Tests | `tests/unit/test_registry.py` (8 passed). |
| I. Results | 1 primary RQ + 5 secondary RQs (RQ1–RQ5), frozen. |
| J. Acceptance | Frozen, versioned, traceable. |
| K. Actual | Met. Open governance items remain: D-021 (superseded by D-032 for the decision layer), D-022, D-035 and D-036 are marked **"Owner review requested"**, with no recorded owner resolution. |
| L. Met? | Yes for design. Governance sign-off is outstanding. |
| M. Evidence | `docs/research_questions.md`, `docs/methodology.md` (§1–§19), `docs/decision_log.md`, `artifacts/registry/` |
| N. Status | 🟢 design / 🟡 four owner reviews pending |

### PHASE 1 — Data validation, cohort construction, temporal splitting

| | |
|---|---|
| A. Objective | Verify the dataset, profile the population, freeze a representative cohort and a leakage-safe split. |
| B. Inputs | FreshRetailNet-50K v1.0, revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e` (train.parquet, eval.parquet). |
| C. Methodology | SHA-256 and schema verification. Data-quality checks. TRAIN-only tier statistics (ABC volume tiers 80/15/5; 1-D k-means stockout tiers). Implicit stratification plus systematic sampling (seed 1000). Size rule: smallest n ∈ {5k, 7k, 9k} meeting SMD ≤ 0.10, TVD ≤ 0.05, CV ≤ 2%, cell ≥ 30 and memory ≤ 2.5 GB. Split 56/14/20 + 7 external. |
| D. Required outputs | dataset manifest, profiling report, data-quality report and log, cohort manifest, members, exclusion log, representativeness, size selection. |
| E. Implementation | `scripts/verify_dataset.py`, `profile_dataset.py`, `build_cohort.py`, `write_population_evidence.py`; `ldr.data.splits`, `ldr.cohort`. |
| F. Execution | EXP-1 (clean rerun), EXP-2 profiling, EXP-3 cohort (2026-09-30). |
| G. Validation | **(this audit)** 22/22 frozen artifacts re-hashed equal to `frozen_phase1_3.json`; git diff `42d73a7..1a07bda` over all Phase 1–3 artifact paths is empty; cohort hash recomputed (`id_set_hash` over members + config + revision) = committed `7f0b57bf…`; 5,000 unique members, 0 duplicates; split dates recomputed from code = artifact. |
| H. Tests | `test_cohort.py` (8), `test_acquisition.py` (5), leakage tests (7), `test_frozen_phase_1_to_3_artifacts_are_unchanged`, `test_cohort_reproducible_from_seed`: all passed. |
| I. Results | See below. |
| J. Acceptance | 5,000-series representative cohort; split exactly as specified; no leakage. |
| K. Actual | As specified. |
| L. Met? | Yes. |
| M. Evidence | `artifacts/manifests/dataset_manifest.json`, `artifacts/reports/profiling/profile.json` (`split`), `artifacts/reports/data_quality/`, `artifacts/cohort/*`, `docs/decision_evidence/D-001…D-024` |
| N. Status | 🟢 COMPLETED — VERIFIED |

Results obtained:

- **Dataset:** train 4,500,000 rows; eval 350,000 rows; both SHA-256 values match the Hugging Face LFS pointers.
- **Population:** 50,000 series, 18 cities, 898 stores, 865 products.
- **Data quality:** 0 duplicates, malformed arrays, nulls, invalid sales or invalid status values. Two anomalies are retained and documented: 17,373 non-positive discounts, and 831,726 partial-hour stockouts treated as lower bounds.
- **Cohort:** **COH-5000-7f0b57bf** (hash `7f0b57bff518896ef9ae0fb69cfa43b42ced4455174fa3da1236f937451c539c`). 0 series excluded; design weight 10.0.
- **Representativeness at n = 5,000:**
  - max |SMD| = 0.0069;
  - max TVD = 0.0087;
  - stability CV ≤ 0.26%;
  - minimum cell = 68;
  - estimated working set 0.346 GB.

  All candidate sizes pass, so the smallest (5,000) was selected.

**Temporal split (verified against `profile.json` and `ldr.data.splits`):**

| Segment | Day index | Dates | Days |
|---|---|---|---|
| Train | 0–55 | 2024-03-28 → 2024-05-22 | 56 |
| Validation | 56–69 | 2024-05-23 → 2024-06-05 | 14 |
| Internal test | 70–89 | 2024-06-06 → 2024-06-25 | 20 |
| External holdout | 90–96 | 2024-06-26 → 2024-07-02 | 7 |

**Leakage controls:**

- Tier and cohort statistics use TRAIN days 0–55 only (`statistics_window`).
- The external holdout is used only structurally before final evaluation.
- Forecast features are built from arrays truncated at the origin, enforced by perturbation tests.
- The final-fit models see no target day after 69 (§Phase 3/4).

### PHASE 2 — Latent demand recovery

| | |
|---|---|
| A. Objective | Reconstruct latent hourly demand in censored hours (06:00–21:59) and select one recovery method on validation only. |
| B. Inputs | Cohort hourly cube; TRAIN days for fitting; TRAIN+VALIDATION for the episode library. |
| C. Methodology | M1 seasonal profile (shrunk hour profile × day-of-week factor); M2 Tobit (log1p latent normal, MLE); M3 LightGBM trained on in-stock TRAIN hours only. Controlled masking with an empirical episode library (Markov stockout-day state, joint start/duration draws). 5 validation replications (seeds 2000–2004); final test masking with seed 3000. Selection by lowest validation daily WAPE, tie-break |WPE|, frozen before test. ρ_DS on natural stockout days. 90% normalized split conformal on validation. |
| D. Required outputs | recovery report, selection, daily recovery, checkpoints, conformal. |
| E. Implementation | `ldr.recovery.*`, `scripts/run_recovery.py`. |
| F. Execution | Run 1 `EXP-4-20260930T220041` **superseded** (Tobit likelihood bug, not used). Run 2 `EXP-4-20260930T220653-2b3ff4c5` is authoritative (clean). |
| G. Validation | Code order verified: `selection.json` is written (`run_recovery.py` l.116–124) **before** the test masking (l.133). The `selection.json` timestamp (22:05:48) is later than the report's `generated_at_utc` (22:04:05) only because the latter is the run start. `test_conformal_calibrated_on_validation_only_and_selection_frozen_on_validation` passes. |
| H. Tests | `test_recovery.py` (8 passed): never below observed, masking hides truth, LOO ratio, Tobit ignores uninformative zero-sale stockout hours, conformal coverage. |
| I. Results | See the table below. |
| J. Acceptance | One method selected on validation and frozen before test; test metrics reported for all methods. |
| K. Actual | **seasonal_profile** selected (validation daily WAPE 19.64% vs GBM 56.14%, Tobit 72.51%). |
| L. Met? | Yes. |
| M. Evidence | `artifacts/recovery/recovery_report.json`, `selection.json`, `artifacts/model_checkpoints/recovery/`, `artifacts/registry/supersessions.json` |
| N. Status | 🟢 COMPLETED — VERIFIED |

Internal-test masking results (seed 3000; 25,275 masked days; daily level):

| Method | Daily WAPE | Daily WPE | Daily MAE | Hourly WAPE | ρ_DS days 0–89 | 90% PI coverage |
|---|---|---|---|---|---|---|
| **Seasonal profile (selected)** | **21.45%** | **+0.77%** | **0.2338** | 113.2% | −0.026 | 87.0% |
| Tobit | 74.92% | +59.17% | 0.8167 | 239.0% | +0.435 | 89.2% |
| LightGBM | 53.44% | +46.15% | 0.5826 | 184.0% | +0.435 | 89.5% |

The raw-sales ρ_DS is −0.559 (days 0–89).

Every value reported in the brief (21.4%, +0.8%, 0.234; 74.9%, +59.2%; 53.4%, +46.2%) matches.

Two notes:

- Hourly-level recovery error is high for every method; only the daily totals are accurate.
- The seasonal-profile conformal interval under-covers (87.0% vs 90% nominal). The project reports this; it was not tuned.

### PHASE 3 — Forecasting (forecast-1.0, frozen)

| | |
|---|---|
| A. Objective | Test whether recovered demand improves 7-day forecasting under an identical protocol. |
| B. Inputs | Raw daily sales (Pipeline A) and recovered daily demand from seasonal_profile (Pipeline B). |
| C. Methodology | Direct multi-horizon LightGBM quantile regression, a separate model per horizon (T+1…T+7) and quantile (Q10/Q25/Q50/Q75/Q90). Q50 is the point forecast. Fixed hyperparameters (400 trees, learning rate 0.05, 31 leaves, min_child_samples 50, feature and bagging fraction 0.8, λ₂ = 1, deterministic, seeds 4000 + slot·10 + h); no tuning. Dev fit on TRAIN targets; final fit on TRAIN ∪ VALIDATION targets (last target day 69). Only observable target days are scored, with an identical mask for both pipelines. Materiality: relative ≥ 10% or absolute ≥ 1. D-021 also added rounded CR models (0.20/0.3333/0.6667/0.80) for h = 1, 2. |
| D. Required outputs | `forecast_report.json`, `forecast_display.parquet`, model hashes. |
| E. Implementation | `ldr.forecasting.{features,models,divergence}`, `scripts/run_forecasting.py`. |
| F. Execution | `EXP-5-20260930T222128-4df802c2` (clean). **86 models** = 5 × 7 × 2 (70) + 4 × 2 × 2 (16), with 43 hashes per pipeline. |
| G. Validation | Phase 3 artifacts are hash-protected and unchanged since `42d73a7`. The final-phase run rebuilt forecast-1.0 as a cache and recorded **700,000 display forecasts bit-identical** (350,000 per pipeline) and dev validation WAPE identical to the committed values. The CHANGELOG's "86/86 model hashes" rebuild claim is **not recorded in a committed artifact**: the registered forecast-1.1 run used `source: "cache"`. Model-level parity is evidenced by the 8 Q20/Q80 h1–2 hashes, which are identical to forecast-1.0. |
| H. Tests | `test_forecasting.py` (5), leakage tests (7): passed. |
| I. Results | See the table below. |
| J. Acceptance | Identical protocol; raw vs recovered compared on identical targets. |
| K. Actual | **Recovery does not improve accuracy.** WAPE is essentially unchanged on the external holdout and slightly worse on validation and internal test. Its effect is **bias correction (centring)**: WPE −9.7% → +0.8% on the external holdout. |
| L. Met? | Yes (the protocol was met; the result is negative for accuracy and positive for bias). |
| M. Evidence | `artifacts/forecast/forecast_report.json` (`validation`, `internal_test`, `external`, `divergence`, `model_hashes`), `forecast_display.parquet`, `quantile_extension_report.json` (`consistency_checks`) |
| N. Status | 🟢 COMPLETED — VERIFIED (the 86/86 model-hash rebuild claim is 🟡 documented only) |

Forecast accuracy, raw vs recovered:

| Segment | WAPE raw → rec | WPE raw → rec | MAE raw → rec | Scored target-days |
|---|---|---|---|---|
| Validation | 32.80% → 34.13% | −1.39% → +11.01% | 0.3294 → 0.3427 | 172,711 |
| Internal test | 33.91% → 34.38% | −7.07% → +4.61% | 0.3585 → 0.3634 | 281,933 |
| **External holdout** | **33.11% → 33.18%** | **−9.71% → +0.78%** | **0.3931 → 0.3940** | 20,581 |

Next-day (h = 1) forecasts with a material change: **61.6%** (internal-test origins) and **60.4%** (external origin 89). This confirms the "≈60%" figure.

### PHASE 4 — Quantile forecast extension (forecast-1.1) and Newsvendor decision layer

| | |
|---|---|
| A. Objective | Provide direct forecasts at the exact Newsvendor critical ratios for every horizon and pipeline. |
| B. Inputs | Frozen forecast-1.0 framework, features, origins and seeds; recovered signal. |
| C. Methodology | New direct LightGBM models at Q20, Q33.3 (1/3), Q66.7 (2/3) and Q80 for h = 1…7, both pipelines. Q50 is reused from forecast-1.0. No interpolation, no nearest-quantile substitution, no tuning, no early stopping. Crossing (D-033): minimum-change L2 projection with Q50 fixed, then a floor at 0. Mapping: Cu/Co 0.25/0.5/1/2/4 → Q20/Q33.3/Q50/Q66.7/Q80. |
| D. Required outputs | 56 new models, evaluation (pinball, coverage), decision-quantile artifacts. |
| E. Implementation | `ldr.forecasting.models` (`NV_QUANTILES`, `nv_seed`, `decision_set`, `coverage`), `ldr.inventory.policy`, `scripts/run_quantile_extension.py`. |
| F. Execution | `EXP-5-20261114T122501-df3e48ad` (clean, commit `36766d2`). **56 final-fit models** (28 per pipeline), plus 35 dev-fit models per pipeline. Q20 and Q80 at h = 1, 2 reuse forecast-1.0 seed slots and are **bit-identical** to the forecast-1.0 CR models by design, so 48 of the 56 are genuinely new fits. |
| G. Validation | **(this audit)** Decision Q50 = frozen forecast-1.0 Q50 exactly (10,000 h = 1 rows and 70,000 seven-horizon rows; max diff 0.0). All 135,000 decision rows are ordered (q20 ≤ q33 ≤ q50 ≤ q67 ≤ q80) and non-negative. Critical ratio = Cu/(Cu+Co) exactly. The pooled evaluation re-pivoted from `quantile_extension_eval.csv` equals the reported table. |
| H. Tests | `test_final_phase.py` (quantile mapping, exact CR, decision set never crosses, minimum-change projection, pinball/coverage hand cases); `test_final_phase_artifacts.py` (extension covers every quantile/pipeline/horizon, hyperparameters equal the frozen framework, evaluation complete, ordering and Q50 reuse): all passed. |
| I. Results | See the tables below. |
| J. Acceptance | Exact levels; same framework; no leakage; small crossing; validation reported. |
| K. Actual | Met. |
| L. Met? | Yes. |
| M. Evidence | `artifacts/forecast/quantile_extension_report.json`, `quantile_extension_eval.csv`, `newsvendor_quantiles_{display,h1}.parquet`, `artifacts/reports/final_phase/tables/t1–t4` |
| N. Status | 🟢 COMPLETED — VERIFIED |

Leakage and crossing results:

- **Leakage:** maximum training target day 69 (final fit) and 55 (dev fit), for both pipelines.
- **Crossing (final fit, which drives the test evaluation and the decisions):**
  - share of forecasts adjusted: 5.0%–6.42% raw, 3.5%–4.1% recovered;
  - mean |adjustment| ≤ 0.0006 units.
- **Crossing (dev fit):** up to 9.3% (raw, h = 7).

"At most 6.4%" is therefore correct for the final fit only.

Quantile validation, primary target (observed sales on stockout-free target days), internal test, all horizons pooled, 281,933 target-days per pipeline. These are the values reported in the brief, **all verified**:

| Quantile | Pinball raw | Pinball rec. | Coverage raw | Coverage rec. |
|---|---|---|---|---|
| Q20 | 0.1185 | 0.1178 | 21.7% | 31.0% |
| Q33.3 | 0.1575 | 0.1588 | 34.8% | 45.9% |
| Q50 | 0.1793 | 0.1817 | 50.4% | 61.7% |
| Q66.7 | 0.1719 | 0.1739 | 65.2% | 75.0% |
| Q80 | 0.1425 | 0.1415 | 77.0% | 84.2% |

The same comparison on the external holdout:

| Quantile | Pinball raw | Pinball rec. | Coverage raw | Coverage rec. |
|---|---|---|---|---|
| Q20 | 0.1279 | 0.1293 | 21.0% | 29.9% |
| Q33.3 | 0.1713 | 0.1728 | 33.5% | 43.6% |
| Q50 | 0.1966 | 0.1970 | 47.8% | 58.4% |
| Q66.7 | 0.1895 | 0.1888 | 62.4% | 72.0% |
| Q80 | 0.1584 | 0.1546 | 74.5% | 82.3% |

**Interpretation (confirmed as documented):**

- Higher recovered coverage is a **centring** effect, not superior accuracy. On stockout-free days, raw quantiles sit near nominal (mean gap 1.6 pp internal) and recovered quantiles sit 9.6 pp high.
- On the diagnostic target (the reconstructed evaluation demand), the picture reverses: raw is 14.4 pp low and recovered 4.2 pp low.
- Neither target is neutral.
- Recovered pinball is lower for only 2 of 5 decision quantiles on the primary target.

### PHASE 5 — Rolling inventory simulation and business-value evaluation (sim-1.1)

| | |
|---|---|
| A. Objective | Test whether re-centred forecasts change daily orders and perishable outcomes, measured by Normalized Total Cost. |
| B. Inputs | T+1 decision quantiles from every origin 69–95; Regime B evaluation demand (observed if observable, otherwise frozen recovered demand); Regime A known demand on the fully observable subset. |
| C. Methodology | Daily end-of-day review. 1-day lead time. FEFO. S ∈ {1, 3, 5, 7}. 7-day burn-in (simulated, not scored). Zero initial state. **Order_t = max(0, Q*_t − InventoryPosition_t)**. Five cost ratios. Grid per regime: 2 pipelines × 5 cost ratios × 4 shelf lives = 40 cells (20 paired comparisons). NTC = (Cu·ΣLost + Co·ΣSpoil)/ΣDemand, Co = 1; ΔNTC% = (NTC_raw − NTC_rec)/NTC_raw × 100. Paired series bootstrap: 1,000 replicates, seed 7000, percentile 95% CI. Interpretation by CI; no p-value; no multiplicity correction. |
| D. Required outputs | Grid, scenario/segment/series results, daily artifacts, report. |
| E. Implementation | `ldr.simulation.simulator` (sim-1.1), `ldr.inventory.policy`, `ldr.economics.value` (`bootstrap_delta_ntc`), `ldr.simulation.outputs`, `scripts/run_simulation.py`. |
| F. Execution | `EXP-7-20261114T122613-10116ddf` (clean, commit `ff262a1`, 39.8 s). Supersedes sim-1.0 `EXP-7-20260930T222244-5788b2b7`. All 9 hard run-time checks recorded true: identical demand, non-negative orders, lead time, Q50 frozen, fill rate in [0,1], positive NTC denominator, ΔNTC% = 100·REV, simulator invariants. |
| G. Validation | See the list below. |
| H. Tests | `test_simulator.py` (15) and `test_final_phase.py` (41): order rule, arrival on t+1, expiry at end of shelf life, FEFO, lost sales and spoilage, a new decision every day, no look-ahead (changing the future does not move decisions ≤ t), identical demand, no cross-series contamination, burn-in, NTC/ΔNTC hand cases, CI rule, bootstrap pairing and reproducibility. `test_final_phase_artifacts.py`: 40-cell grid complete, metrics consistent, bootstrap reproducible, daily replay exact. All passed. |
| I. Results | See below and §12. |
| J. Acceptance | Complete 40-cell grids for both regimes; paired CIs; rolling decisions; no look-ahead. |
| K. Actual | Met. |
| L. Met? | Yes. |
| M. Evidence | `artifacts/simulation/*`, `artifacts/reports/final_phase/tables/t5–t12`, `docs/results_final_phase.md` |
| N. Status | 🟢 COMPLETED — VERIFIED |

Validation performed in this audit:

- **Grid completeness:**
  - 240 rows = 120 at L = 1 plus 120 at L = 2;
  - 0 duplicate keys;
  - each L = 1 regime/window/intensity block has exactly 20 (cost ratio × shelf life) combinations.

  Six blocks are present:

  | Regime | Window | Intensity | Series |
  |---|---|---|---|
  | B | internal | NONE | 5,000 |
  | B | external | NONE | 5,000 |
  | A | internal | NONE | 120 |
  | A | internal | LOW | 120 |
  | A | internal | MEDIUM | 120 |
  | A | internal | HIGH | 120 |
- **Metric recomputation:** NTC_raw, NTC_rec and ΔNTC% were recomputed from the stored lost, spoilage and demand for all 240 rows (max error ≤ 6e-14).
- **Paired demand:** demand is identical for raw and recovered in all 209,600 series × scenario rows. Sales ≤ demand. Lost = demand − sales.
- **Bootstrap:** an independent implementation (multinomial series resampling, seed 7000, series ordered by store and product) reproduces every point estimate and every CI bound of all 120 L = 1 cells to ≤ 1.4e-14 pp, with **0 verdict mismatches**.
- **Rolling decisions:** each day's order-up-to level equals the h = 1 forecast from **that same day's origin**, for all 5 ratios × 2 pipelines (max diff 0.0). The simulation therefore re-decides every day; there is no static day-89 order.
- **Replay:** a FEFO simulator written separately from the frozen spec reproduces all **40 Regime B** NTC values (≤ 1e-16) and the committed daily reference trajectories (orders and lost sales ≤ 1e-6).
- **Regime A eligibility:**
  - 120 series with 0 censored days in 70–89;
  - stockout-day share before the test window 33.5%, against 44.8% for the cohort;
  - identified structurally on 2026-09-30 (D-001 evidence), before any simulation.

**Daily event order (as implemented and frozen in §13/§19.3).** The brief's checklist puts expiry before demand. The frozen specification defines a batch received on day t as sellable on days t…t+S−1, expiring at the **end** of day t+S−1. The implementation therefore runs:

1. receive yesterday's order;
2. serve demand FEFO (sales = min(demand, stock); lost = demand − sales);
3. expire units at the end of their last usable day and record spoilage;
4. record end-of-day on-hand;
5. read the T+1 forecast from origin t at the cost-ratio quantile;
6. order max(0, Q* − IP).

This is equivalent to "expire at the start of day t+S". It is **not a deviation** from the frozen specification.

The "generate next-day forecast" step uses pre-computed rolling-origin forecasts (one per origin 69–95, each using information ≤ t). This is the documented open-loop design (limitation L-3).

**Regime design and interpretation:**

| | Regime A, known-demand reference | Regime B, main natural-stockout experiment |
|---|---|---|
| Series | **120** cohort series whose 20 internal-test days are all observable | all **5,000** cohort series |
| Realized demand | observed sales: known on every simulated day | observed sales on observable days; **frozen recovered demand on natural-stockout days** (common proxy for both policies) |
| Windows | internal test, days 70–89 (13 scored) | internal test (70–89, 13 scored) and external holdout (83–96, 7 scored) |
| Variants | NONE (plain reference); LOW/MEDIUM/HIGH artificial censoring of the forecast history (seeds 3101–3103) | NONE |
| Strength | true demand, no reconstruction | whole cohort, real stockout days |
| Weakness | small, selected, low-stockout subset (33.5% vs 44.8% prior stockout days); not evidence about natural stockouts | demand on stockout days is the recovered estimate, the same signal Pipeline B learns from; **upper-leaning** |

Regime A is documented in methodology §19.4, `results_final_phase.md` §8/§10 and app view 11 as a reference and **not** the main 5,000-series experiment. No artifact treats it as the main experiment. The positive Regime B result must always be presented with the caveat that Regime B uses recovered evaluation demand as the realized-demand proxy on natural stockout days.

### FINAL INTEGRATION, REPORTING AND REPRODUCIBILITY

| | |
|---|---|
| A. Objective | Package results for the app and database; generate the final report; make every result reproducible. |
| B. Inputs | All result artifacts. |
| C. Methodology | Run order: `run_quantile_extension.py` → `run_simulation.py` → `package_results.py` → `write_final_phase_report.py`; the replay script supplies daily trajectories on demand (§19.7, D-038). |
| D. Required outputs | 14 tables, 7 figures, `results_final_phase.md`, `final_phase_summary.json`, serving tables. |
| E. Implementation | Present. |
| F. Execution | Report generated 2026-11-14T16:44:38Z (commit `d2dc103`). |
| G. Validation | **(this audit, in a scratch clone)** Re-running `write_final_phase_report.py` reproduced all **14 tables, 7 PNG figures and `docs/results_final_phase.md` byte-identically**; only `generated_at_utc` in `final_phase_summary.json` changed. Re-running `package_results.py` reproduced all 24 `artifacts/app/*.parquet` **byte-identically**. Tables correspond to the grid and to Neon (`scenario_value.delta_ntc_pct` and CIs = grid ≤ 7e-15). |
| H. Tests | `test_final_phase_report_matches_the_result_artifacts`, `test_no_monetary_amounts_in_generated_results`: passed. |
| I. Results | 14 tables (t1, t2, t3, t4, t5, t6, t7, t8, t9a, t9b, t9c, t10, t11, t12) and 7 figures (fig1 calibration … fig7 daily portfolio). They cover the mapping, quantile evaluation (pooled, by horizon), crossing, the full grid, summaries by cost ratio and shelf life, verdict counts, mechanisms (B external, B internal, A), Regime A censoring intensity, segments, and sim-1.1 vs sim-1.0. |
| J. Acceptance | 14 tables, 7 figures, reproducible. |
| K. Actual | Met. Documentation currency is **not** met (§10). |
| L. Met? | Report: yes. Older documents: no. |
| M. Evidence | `artifacts/reports/final_phase/`, `docs/results_final_phase.md` |
| N. Status | 🟢 report and packaging / 🟠 surrounding documentation |

**Reproducibility for another researcher:**

- **Present:** fixed seeds (1000; 2000–2004; 3000; 3100–3103; 4000+; 7000; 8000–8004), frozen cohort and hash, split code, configs, registry with config hashes and commits, model hashes, checkpoints for recovery, all scripts, migrations, ingestion and validation code, decision log and methodology.
- **Not committed but regenerable:**
  - the raw dataset (public, pinned revision, SHA-256 verified by `download_dataset.py`);
  - forecast model binaries (deterministic, hash-checked on rebuild; about 25 min of 3-thread training);
  - the ~73 MB full daily trajectory set (Regime B), which **is regenerable exactly from `whatif_inputs.parquet`**, as verified here.
- **Not replayable from committed artifacts alone:** Regime A *daily* trajectories (only their per-series totals and daily portfolio totals are committed). Regenerating them requires the dataset and models (`run_simulation.py`). D-038 does not require them.

### STREAMLIT / APPLICATION INTEGRATION (code state only; nothing was run against production)

| | |
|---|---|
| A. Objective | Decision-support app reading Neon (or the committed serving tables offline). |
| B. Inputs | 24 serving tables; HITL tables. |
| C. Methodology | Read-only app role; no research computation in the app; what-if replays use the research simulator. |
| D. Required outputs | Pages updated for sim-1.1; new view 11. |
| E. Implementation | Router `Home.py` with 11 views: Story 01–05, Decision 06–08, Evidence 09–11. **View 11 "Ordering & Final Results" exists** (+277 lines). Final-phase changes: 05 (36 lines), 06 (6), 08 (9), 09 (10), Home (+1, registers view 11); `ldr.app.data/ui/whatif` updated. Views 01, 02, 03, 04, 07 and 10 were not changed in the final phase. |
| F. Execution | Offline AppTest render of Home and all 11 views: **12/12 pass** in this audit. |
| G. Validation | Data contract checked against live Neon: every table the views read exists. **Column sets of all 24 serving tables in Neon are identical to the committed parquet.** View 11 reads `quantile_eval`, `forecast_quantile_extension`, `scenario_value` (new CI and divergence columns), `simulation_runs` (`ntc_normalized`), `whatif_inputs` (`up_to_*_r025…r4`), `scenarios`, `store_skus` and `app_metadata`. `whatif.py` maps cost ratios to the `r025/r05/r1/r2/r4` column names used in both Neon and the parquet. **No runtime mismatch found.** |
| H. Tests | `test_app_pages.py` (12), `test_data_source.py` (4): pass. Live `test_neon.py` (16): skipped here; owner-reported 16 passed in 40.63 s, with no artifact in the repository. |
| I. Results | — |
| J. Acceptance | App renders on Neon with sim-1.1 data; Cloud deployment verified. |
| K. Actual | Offline verified; live and Cloud not verified in this audit. |
| L. Met? | Not yet (intentionally deferred). |
| M. Evidence | `app/streamlit/`, `src/ldr/app/`, `tests/integration/test_app_pages.py`, `test_neon.py` |
| N. Status | 🟢 code and offline / 🟡 live Neon render / 🔴 Cloud deployment verification |

Observations (not defects):

- Views read the legacy `scenario_value.rev`, `rev_ci_low` and `rev_ci_high` columns. In sim-1.1 these equal ΔNTC%/100 exactly (verified ≤ 1.5e-14), so the displayed values are consistent with the final results. Some labels say "REV" next to "ΔNTC%".
- `simulation_daily` is loaded in Neon and allow-listed in `Repository`, but no view reads it.
- View 08 and view 10 show `simulated_ntc` as the **un-normalized** mismatch cost ("numerator of NTC"). The 3 legacy manager decisions (Cu/Co = 1, whose Q50 is unchanged) use the same unit.
- `Repository` caches small tables per process. A Streamlit Cloud process started before the production load would serve cached pre-final-phase tables until it is rebooted (`deployment.md` "reboot the Streamlit app").
- Per-series `portfolio_indicators.default_rev` has extreme values (minimum −74,334) because the per-series denominator can be near zero. View 07 shows the share > 0 and per-row values, not a mean.

### DATABASE / NEON PRODUCTIONIZATION

All checks were run read-only against `falling-sunset-49640331 / ldr` on 2026-11-14.

| Check (validate.py name) | Result in this audit | How |
|---|---|---|
| connect_as_app_role | not re-run as `ldr_app` (credentials unavailable here); role exists, not superuser/createrole/createdb | `pg_roles` |
| migrations_applied | `001_init`, `002_app_role` (2026-10-01), `003_final_phase` (2026-11-14 22:09:58 UTC) | `schema_migrations` |
| required_tables_exist | 28 tables: 24 serving + `users`, `manager_decisions`, `decision_history` + `schema_migrations` | `information_schema` |
| constraints_valid | p 28, f 20, c 22, u 1, n 141; **0 not validated** | `pg_constraint` |
| indexes_present | 36 | `pg_indexes` |
| row_counts_match_artifacts | **24/24 equal** | exact `count(*)` vs parquet |
| no_raw_dataset_scale_tables | max 485,000 rows; no `%hour%` table | SQL |
| cohort_matches | `COH-5000-7f0b57bf`, full hash, 5,000 | SQL vs manifest |
| experiment_ids_match | 10 = 10 (identical list) | SQL vs parquet |
| model_versions_match | 145; md5 of sorted IDs identical | SQL vs parquet |
| scenarios_match | 240; md5 identical | SQL vs parquet |
| numeric_parity | **19/19** sums within 1e-5 relative; non-null counts identical | SQL `sum(::float8)` vs parquet |
| no_unexpected_nulls | 0 | SQL |
| na_semantics_preserved | 0 violations | SQL |
| deny_update_serving / deny_create_table / deny_truncate | `ldr_app` has no UPDATE on `scenarios`, no TRUNCATE on `app_metadata`, no CREATE on schema `public`, no INSERT on `recovery_results`, no DELETE on `scenario_value` | `has_table_privilege` / `has_schema_privilege` (probes not executed) |
| app_can_write_hitl_tables | INSERT on `manager_decisions` and `decision_history`: true | `has_table_privilege` |

Production row counts (all equal to the committed artifacts):

| Table | Rows | Table | Rows |
|---|---|---|---|
| recovery_results | 485,000 | simulation_results | 209,600 |
| whatif_inputs | 135,000 | decision_recommendations | 100,000 |
| forecast_results | 70,000 | forecast_quantile_extension | 70,000 |
| simulation_daily | 9,120 | store_skus | 5,000 |
| cohort_members | 5,000 | portfolio_indicators | 5,000 |
| segment_results | 3,320 | stores | 867 |
| quantile_eval | 736 | skus | 542 |
| simulation_runs | 480 | scenarios | 240 |
| scenario_value | 240 | model_versions | 145 |
| forecast_runs | 84 | cohort_representativeness | 56 |
| app_metadata | 16 | recovery_runs | 12 |
| experiment_runs | 10 | cohorts | 1 |
| manager_decisions | 3 | decision_history | 3 |
| users | 0 | schema_migrations | 3 |
| **Serving total (24 tables)** | **1,100,469** | | |

**Ingestion (144,921 inserted / 283,166 updated / 0 deleted / 672,382 unchanged).** The repository records these figures only as a *replica rehearsal*. Commit `1a07bda` says "the serving-data load is still pending". The production statistics counters (`pg_stat_user_tables`, never reset) reconcile exactly with that rehearsal:

- **Updates:** Σ n_tup_upd over serving tables = 566,332 = 2 × 283,166.
- **Inserts:** each new-table and new-row insert count is exactly 2× the per-run figure, and the per-run inserts sum to 144,921:

  | Table | Rows inserted per run |
  |---|---|
  | `whatif_inputs` | 65,000 |
  | `forecast_quantile_extension` | 70,000 |
  | `simulation_daily` | 9,120 |
  | `quantile_eval` | 736 |
  | `model_versions` | 56 |
  | `app_metadata` | 7 |
  | `experiment_runs` | 2 |
- **Deletes:** 0 on every serving table.
- **Total:** 144,921 + 283,166 + 672,382 = 1,100,469 = the current serving total.

The doubling is consistent with one rolled-back `--dry-run` followed by one committed `--upgrade` (statistics counters include aborted transactions). The final-phase tables were last analyzed at 22:49 UTC on 2026-11-14, after the last commit (22:11 UTC).

**Phase 1–3 preservation:** `stores`, `skus`, `store_skus`, `cohorts`, `cohort_members`, `cohort_representativeness`, `recovery_runs`, `recovery_results`, `forecast_runs` and `forecast_results` all show **0 updates and 0 deletes**; their last auto-analyze is 2026-10-01.

**HITL:**

- `manager_decisions` = 3 (ids 16, 17, 18; created 2026-10-05 and 2026-10-28; all Cu/Co 1, S 3, L 1, day 89).
- `decision_history` = 3 (one `created` row each).
- `users` = 0.

**App metadata:** 16 keys, including `simulation_version = sim-1.1`, `forecast_extension_version = forecast-1.1`, both final-phase experiment IDs, the NTC definition, `bootstrap_replicates = 1000`, `primary_lead_time = 1` and `default_scenario = B-external-NONE-R1.0-S3-L1`.

**Discrepancy:** `artifacts/reports/neon_validation.json` (committed) is from **2026-10-04**. It lists migrations 001–002, 21 tables, `experiment_runs` 8, `model_versions` 89 and `whatif_inputs` 70,000. It does **not** document the final production state. The owner-reported `python scripts/validate_neon.py → OVERALL: PASS` and `16 passed in 40.63s` for the final state are therefore **DOCUMENTED — VERIFICATION INSUFFICIENT** from repository evidence. This audit independently re-verified the read-only checks above; all pass.

**Database status:** 🟢 COMPLETED — VERIFIED (content, schema, parity, privileges, preservation) / 🔴 the current validation report is not committed.

---

## 5. Research-question audit

The repository contains **one primary research question and five secondary research questions (RQ1–RQ5)**. This holds in both the original v1 (`3b17426`, 2026-09-26) and the frozen v2 (2026-10-01). **No question labelled "RQ6" exists anywhere in the repository.** The "six RQs" are therefore taken to be the primary RQ plus RQ1–RQ5; no wording was invented. Current wording is from `docs/research_questions.md` and `docs/methodology.md` §1.

| RQ | Exact RQ (current wording) | Method used | Experiment / Phase | Evidence | Result | Answer status | Caveats |
|---|---|---|---|---|---|---|---|
| Primary | Does latent-demand recovery from censored retail sales change replenishment decisions and create measurable business value in perishable retail inventory? | Full evidence chain: recovery → raw vs recovered forecasts → rolling Newsvendor orders at exact CR quantiles → FEFO simulation → NTC, ΔNTC%, paired bootstrap | Phases 2–5; sim-1.1 (EXP-7-20261114T122613-10116ddf), Regimes A and B | business_value_grid.csv; results_final_phase.md §4–§8; final_phase_summary.json | Decisions change in every cell (Regime B: 40.1–63.2% of daily orders materially different). NTC is lower with recovered demand in 20/20 + 20/20 Regime B cells (+8.6…+38.2%) and in 12/20 Regime A reference cells (8 unclear, 0 higher). | **COMPLETELY ANSWERED** | Regime B uses recovered demand as the realized-demand proxy on stockout days (upper-leaning). Regime A is a small low-stockout subset. Values are relative, not monetary. One retailer and quarter. |
| RQ1 | How much demand information is distorted by stockouts? | Population profiling of stock flags; observability; recovered vs observed gap; ρ_DS on natural stockout days | Phases 1–2 (EXP-2, EXP-4) | profile.json; recovery_report.json; recovery_results | 44.3% of population store-SKU-days have a daytime stockout (55.7% observable); cohort 44.2% censored days (0–89); recovered demand exceeds recorded sales by 19.5%; ρ_DS of recorded sales −0.559. | **COMPLETELY ANSWERED** | The 19.5% gap is model-based (seasonal-profile recovery), not observed. |
| RQ2 | Can latent demand be recovered under realistic censoring? | Three methods; controlled masking with an empirical episode library (5 validation reps, test seed 3000); WAPE/WPE/MAE hourly and daily; ρ_DS; 90% conformal | Phase 2 (EXP-4-20260930T220653-2b3ff4c5) | recovery_report.json; selection.json | Yes at the daily level: seasonal profile test WAPE 21.4%, WPE +0.8%, MAE 0.234; ρ_DS ≈ 0. Tobit (74.9%, +59.2%) and GBM (53.4%, +46.2%) over-predict. | **COMPLETELY ANSWERED** | Hourly WAPE about 113%. Conformal coverage 87% < 90%. Masking is demand-independent (MNAR coupling not reproduced). Natural-stockout truth is unobservable. |
| RQ3 | Does recovered demand improve 7-day forecasting? | Parallel direct LightGBM quantile pipelines, identical features, hyperparameters, origins and scoring masks | Phase 3 (EXP-5-20260930T222128-4df802c2); Phase 4 quantile diagnostics (EXP-5-20261114T122501-df3e48ad) | forecast_report.json; quantile_extension_eval.csv | No accuracy improvement: external WAPE 33.1% → 33.2%, internal 33.9% → 34.4%, validation 32.8% → 34.1%. Bias corrected: external WPE −9.7% → +0.8%. ~60% of next-day forecasts change materially. | **COMPLETELY ANSWERED** | Scoring is on observable days only, which excludes the higher-demand stockout days. Coverage differences are centring, not accuracy. |
| RQ4 | Do improved forecasts actually change inventory decisions and operational outcomes? | Rolling daily Newsvendor at exact CR quantiles; FEFO perishable simulation; NTC and mechanism metrics; paired bootstrap | Phase 5 (sim-1.1), Regimes A and B, internal and external | business_value_grid.csv; t5, t9a–c | Yes: orders differ materially on 40–63% of days (Regime B). Lost sales fall and fill rate rises in 20/20 Regime B cells per window (reference cell 74.8% → 81.4%). Spoilage and exposure rise. NTC is lower in all Regime B cells and 12/20 Regime A cells. | **COMPLETELY ANSWERED** | The premise 'improved forecasts' does not hold for accuracy: forecasts are re-centred, not more accurate. Regime B caveat as above. |
| RQ5 | Under what stockout, volume, category, cost-ratio, shelf-life and uncertainty conditions does recovery matter most? | Predefined grid (5 Cu/Co × 4 shelf lives × regimes, L=2 sensitivity); Regime A censoring intensities; segment results by volume tier, stockout tier, category and recovery confidence | Phase 5 (sim-1.1) | business_value_grid.csv; segment_results; t6, t7, t10, t11 | Shelf life: smallest gain at 1 day (Regime A: none). Cost ratio: Regime B gain rises with Cu/Co; Regime A gain falls and vanishes at Cu/Co=4. Censoring intensity: Regime A gain grows to +48.4% (HIGH). Segments (reference cell): High stockout tier +33.0%, LOW recovery confidence +54.2%, volume tier A +26.5% vs C +21.8%. | **COMPLETELY ANSWERED** | Answered per the frozen evidence definition. Segment heterogeneity is point estimates without CIs (Regime B segments carry the reconstructed-demand caveat; some Regime A segments are tiny). |

**Do Phases 1–5 collectively provide evidence for all six questions?**

- **Yes.** Phase 1 → RQ1; Phase 2 → RQ1/RQ2; Phase 3 → RQ3; Phase 4 → bridges RQ3 to RQ4; Phase 5 → RQ4, RQ5 and the primary RQ.
- Statistical improvement (RQ2, RQ3) and operational improvement (RQ4, RQ5) are reported separately, as required.
- The project does **not** argue "accuracy improved, therefore value improved". Accuracy did not improve, and value is attributed to re-centring.

---

## 6. Numerical results (major final results)

| # | Result | Value | Label | Source |
|---|---|---|---|---|
| 1 | Population store-SKU-days with a daytime stockout | 44.3% (observable share 55.7%); 19.9% of trading hours out of stock (documented only) | Population | `final_results.json` rq1 (55.7%); `professor_results_summary.md` (19.9%: documented, not re-derived in this audit) |
| 2 | Cohort censored days (0–89) | 44.23% | Cohort | `recovery_results` (recomputed) |
| 3 | Recovered vs recorded demand (0–89) | +19.46% | Cohort, estimate | `recovery_results` (recomputed) |
| 4 | ρ_DS raw → seasonal profile | −0.559 → −0.026 (days 0–89); −0.478 → +0.036 (70–89) | Natural stockout days | `recovery_report.json` |
| 5 | Recovery, seasonal profile (selected) | WAPE 21.4%, WPE +0.8%, MAE 0.234 | Internal-test masking (seed 3000) | `recovery_report.json` |
| 6 | Recovery, Tobit | WAPE 74.9%, WPE +59.2% | Internal-test masking | same |
| 7 | Recovery, LightGBM | WAPE 53.4%, WPE +46.2% | Internal-test masking | same |
| 8 | Recovery selection basis | Validation daily WAPE 19.6% / 56.1% / 72.5% (SP / GBM / Tobit) | Validation (5 reps) | `selection.json` |
| 9 | Conformal 90% PI coverage (SP) | 87.0% | Internal-test masking | `recovery_report.json` |
| 10 | Forecast, raw | WAPE 33.1%, WPE −9.7%, MAE 0.393 | External holdout | `forecast_report.json` |
| 11 | Forecast, recovered | WAPE 33.2%, WPE +0.8%, MAE 0.394 | External holdout | same |
| 12 | Forecast, internal test | WAPE 33.9% → 34.4%; WPE −7.1% → +4.6% | Internal test | same |
| 13 | Material h = 1 forecast change | 61.6% / 60.4% | Internal test / external | same |
| 14 | Quantile validation (Q20…Q80) | see Phase 4 table: coverage raw 21.7/34.8/50.4/65.2/77.0%, rec. 31.0/45.9/61.7/75.0/84.2% | Internal test, primary target | `quantile_extension_eval.csv` |
| 15 | Quantile crossing adjustment | ≤ 6.42% of forecasts (final fit), mean ≤ 0.0006 | Final fit | `quantile_extension_report.json` |
| 16 | ΔNTC% range, verdicts | +8.6% … +33.8%; CI > 0 in **20/20** | **Regime B, external holdout** | `business_value_grid.csv` |
| 17 | ΔNTC% range, verdicts | +11.0% … +38.2%; CI > 0 in **20/20** | **Regime B, internal test** | same |
| 18 | ΔNTC% range, verdicts | −1.3% … +19.6%; **12/20** CI > 0, **8/20** contain 0, **0** below | **Regime A (NONE), 120 series** | same |
| 19 | Regime A with artificial censoring | CI > 0 in 60/60 (LOW +4.9…+41.1; MEDIUM +5.9…+45.0; HIGH +8.9…+48.4) | Regime A LOW/MEDIUM/HIGH | t10 |
| 20 | **Reference cell** NTC raw → rec | 0.2525 → 0.1871 | Reference cell (B external, Cu/Co 1, S 3) | grid row `B-external-NONE-R1.0-S3-L1` |
| 21 | Reference cell ΔNTC% (95% CI) | **+25.9% [+24.6, +27.1]** | Reference cell | same |
| 22 | Reference cell mechanism | lost-sales rate 25.2% → 18.6%; fill rate 74.8% → 81.4%; spoilage/demand 0.09% → 0.16%; spoilage/received 0.13% → 0.19%; exposure 0.094 → 0.140; mean daily order 0.868 → 0.947 (+9.0% volume); 47.7% of daily orders materially different; 90.4% of series lower cost, 9.2% higher | Reference cell | same |
| 23 | Material order change range | 40.1%–56.9% (external holdout); 45.1%–63.2% (internal test) | Regime B, L = 1, all 20 cells per window | grid (recomputed) |
| 24 | sim-1.1 vs superseded sim-1.0 | max |ΔΔNTC| 0.54 pp, mean 0.10 pp; 0 verdict changes (primary); 1 incl. L = 2 | Comparison | t12, `final_phase_summary.json` |
| 25 | Bootstrap | 1,000 replicates, seed 7000, paired series; 120/120 L = 1 CIs reproduced bit-exactly | All primary cells | this audit |
| 26 | Simulation counts | Regime B 5,000 series × (13 or 7 scored days); Regime A 120 series × 13; 240 scenario rows (120 L = 1 primary + 120 L = 2 sensitivity); 209,600 series results; 9,120 daily portfolio rows | sim-1.1 | `simulation_report.json` |
| 27 | Production DB | 24/24 row counts; 19/19 numeric parity; 1,100,469 serving rows; 3 manager decisions / 3 history rows; migrations 001–003 | Production database validation | Neon (this audit) |
| 28 | Ingestion | 144,921 ins / 283,166 upd / 0 del / 672,382 unchanged (reconciled via counters) | Production database | Neon `pg_stat_user_tables` |
| 29 | Tests (offline) | 179 collected; 160 passed, 19 skipped, 0 failed; ruff clean | Local/offline | this audit |
| 30 | Tests (live Neon) | 16 passed in 40.63 s (owner-reported; not recorded; not re-run) | Production (reported) | owner statement |

---

## 7. Statistical methodology audit

| Requirement | Implemented | Executed | Evidence | Status |
|---|---|---|---|---|
| Unit = store-SKU series, resampled with replacement | `bootstrap_delta_ntc`: multinomial(n, 1/n) weights over series | yes | `src/ldr/economics/value.py` l.94–120 | 🟢 |
| Raw/recovered pairing preserved | the same weights are applied to raw cost, recovered cost and demand | yes | code; `test_bootstrap_preserves_the_raw_recovered_pairing` | 🟢 |
| 1,000 replicates, seed 7000 | `n_boot = 1000`, `bootstrap_seed = 7000` in every grid row | yes | grid columns | 🟢 |
| 95% percentile CI | `np.quantile(vals, [0.025, 0.975])` | yes | code | 🟢 |
| CI-based interpretation, no p-value centrepiece | verdict from CI only; no p-values computed | yes | `ci_verdict`; reports | 🟢 |
| No multiple-testing correction; grid is a predefined sensitivity analysis | stated in methodology §19.6, D-037 and the report §7 | yes | docs | 🟢 |
| Independent reproduction | 120/120 L = 1 cells, 0 verdict mismatches | **this audit** | §4 Phase 5 | 🟢 |

---

## 8. Methodology deviation check

No deviation from the frozen specification (methodology v2 + §19, decision log D-001…D-038) was found. Items checked:

- **Split boundaries:** match.
- **TRAIN-only fitting:** recovery parameters and tier statistics use TRAIN only.
- **Selection rule:** validation-only and frozen before test.
- **Identical forecast protocol across pipelines:** confirmed (test plus report).
- **Seeds:** the scheme matches.
- **Exact critical ratios:** Q50 reused, no interpolation.
- **Crossing:** handled as specified in D-033.
- **Simulator:** event order per §13/§19.3; L = 1 primary grid.
- **Metrics:** NTC per D-034; both spoilage denominators reported per D-035.
- **Bootstrap:** per D-037.
- **Daily artifacts:** per D-038.
- **Out-of-scope items:** none implemented (perfect-information benchmark, monetary values, closed loop).

These points differ from the brief's checklist wording, not from the frozen specification:

1. **Expiry timing.** The checklist says expiry happens before demand; the specification says expiry happens at the end of the last usable day. The two are equivalent.
2. **Forecast timing.** The checklist says the forecast is generated inside the loop; the implementation uses pre-computed rolling-origin forecasts (open loop, L-3).
3. **"56 new models".** 8 of the 56 are bit-identical to forecast-1.0 models by the frozen seed scheme.
4. **"At most 6.4% crossing".** This holds for the final fit only.

Four implementation decisions remain flagged **"Owner review requested"**: D-021 (superseded for the decision layer), D-022 (L = 0 ≡ L = 1), D-035 (two spoilage denominators) and D-036 (L = 2 outside the primary grid). These are governance sign-offs, not deviations.

---

## 9. Testing and validation catalogue

| Category | Module(s) | Collected | Passed | Failed | Skipped | Deselected* | What it validates |
|---|---|---|---|---|---|---|---|
| Unit | `tests/unit/` (cohort 8, decoupling 10, forecasting 5, recovery 8, registry 8, utils 14) | 53 | 53 | 0 | 0 | 0 | tiers, sampling, size rule; ρ_DS; isotonic/divergence/pinball, seed grid; masking hides truth, Tobit/conformal; registry provenance; hashing and config |
| Data quality | `tests/data_quality/test_acquisition.py` | 5 | 5 | 0 | 0 | 1* | download/manifest verification (1 test marked `dataset`, which passed because the committed manifest exists) |
| Leakage | `tests/leakage/test_forecast_leakage.py` | 7 | 7 | 0 | 0 | 0 | features ignore the future; only the target calendar comes from the future; pipelines share non-signal features; split boundaries and complete origins |
| Simulation | `tests/simulation/test_simulator.py` (15), `test_final_phase.py` (41) | 56 | 56 | 0 | 0 | 0 | order rule, lead time, FEFO, expiry, invariants, burn-in, rolling decisions, no look-ahead, identical demand, NTC/ΔNTC, CI rule, bootstrap pairing and reproducibility, quantile mapping and crossing |
| Integration (offline artifacts) | `test_final_phase_artifacts.py` (16), `test_artifact_consistency.py` (7), `test_data_source.py` (4) | 27 | 27 | 0 | 0 | 0 | frozen-hash guard; extension completeness; 40-cell grids; bootstrap reproduction; daily replay; report ↔ artifacts; no currency; serving tables ↔ DB schema; what-if reproduction; app never uses admin credentials; offline/unreachable status |
| UI (headless) | `test_app_pages.py` | 12 | 12 | 0 | 0 | 0 | Home and all 11 views render without exception (Streamlit AppTest, offline backend) |
| Database (scratch) | `test_upgrade.py` | 3 | 0 | 0 | **3** | 0 | atomic row-level upgrade (needs `LDR_SCRATCH_DATABASE_URL`) |
| Database (live Neon) | `test_neon.py` | 16 | 0 | 0 | **16** | 0 | validate() passes; repository reads Neon (5,000 series, 97/27/14 rows); 11 pages render from Neon; router reports live Neon; status verified; HITL override persists with history (**writes to and then cleans production**) |
| **Total (this audit)** | 16 modules | **179** | **160** | **0** | **19** | — | run time 9.6 s; Python 3.13.18 with pinned requirements |

\*CI subset (`-m "not dataset"`): 159 passed, 19 skipped, 1 deselected.

Further checks:

- **Lint:** `ruff check src scripts tests app` reports *All checks passed!*
- **Validation scripts:** `scripts/validate_neon.py` was not run (it writes a tracked file); see §4 Database.
- **Model reproducibility checks:**
  - the forecast-1.1 run's consistency checks (frozen-base display parity, Q20/Q80 hash identity, dev WAPE identical);
  - frozen Phase 1–3 hash manifest (22/22);
  - report and packaging regeneration (byte-identical);
  - independent simulator replay and bootstrap (exact).
- **Browser/UI:** there is no real-browser (Playwright) test in the repository; only headless AppTest exists.
- **Owner-reported live results (not re-run, not recorded):** `LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py` → 16 passed in 40.63 s. The 16 are:
  - `test_validation_report_passes` (1);
  - `test_repository_reads_from_neon` (1);
  - `test_pages_render_from_neon` × 11 views;
  - `test_router_reports_live_neon_backend` (1);
  - `test_repository_status_is_verified_live` (1);
  - `test_hitl_override_persists_with_history` (1).

---

## 10. Documentation currency audit

| Document | Last changed | State | Issues found |
|---|---|---|---|
| `docs/results_final_phase.md` | `d2dc103` (2026-11-14) | **Current** (byte-identical on regeneration) | none |
| `docs/methodology.md`, `decision_log.md`, `assumption_register.md` | 2026-11-14 | **Current** | 4 "owner review requested" flags open |
| `docs/research_questions.md` | 2026-10-15 | Current (frozen) | none |
| `docs/data_dictionary.md` | 2026-11-14 | Current | not audited line by line |
| `README.md` | `1a07bda` | **Partly outdated** | Status row 10 says "sim-1.0 data live; migration 003 and the sim-1.1 tables await the owner's go-ahead", which the live Neon state contradicts. Row 11 says "Cloud deploy needs owner sign-in". |
| `CHANGELOG.md` | `1a07bda` | **Partly outdated** | "The serving-data load is pending"; ingestion numbers are labelled "rehearsed on a replica" |
| `docs/deployment.md` | `1a07bda` | **Partly outdated** | §0a "Serving data … Not yet loaded"; §0 still lists migrations 001/002, "Live tests … 13/13" and 955,548 rows |
| `artifacts/reports/neon_validation.json` | 2026-10-05 | **Stale** | pre-final-phase validation (2026-10-04) |
| `docs/results.md` | `d2dc103` | Superseded for RQ4–RQ5 (banner present) | sim-1.0 values: Regime B ext +8.7…+33.7 (now +8.6…+33.8); internal max +38.1 (now +38.2); un-normalized NTC 1.176e+04/8715; DRI HIGH 2,688 / MEDIUM 873 (now 2,689 / 872) |
| `docs/resume_evidence_pack.md` | `fdafc77` (2026-10-15) | **Outdated, no banner** | sim-1.0 values: "+8.7% to +33.7%", "+38.1%", material order change "39.3%–56.9%" (now 40.1%–56.9%), "8 registry records" (now 10), rounded 0.3333/0.6667 quantiles. Calls Regime A "the credible causal test", which conflicts with §19.4 ("a reference experiment on a low-stockout subset … not evidence about natural stockouts"). Cites the stale `final_results.json`. |
| `docs/professor_results_summary.md` (+ PDF) | 2026-10-15 | Scoped "through model testing" | "Decisions and value are the next stage". Accurate for its date but incomplete as a final summary. The PDF keeps the pre-DemandLens title. |
| `docs/results_to_model_testing.md` (+ PDF) | 2026-10-15 | Scoped "through model testing" | same as above |
| `artifacts/reports/final_results.json` | 2026-10-01 | **Stale (sim-1.0)** | superseded by `artifacts/reports/final_phase/final_phase_summary.json`; not marked as such |
| `docs/research_log.md` | 2026-11-14 | Current to the final phase | lists the same open items (D-035, D-036, Neon update, stale documents) |
| `configs/forecasting.yaml` | 2026-11-14 | Partly stale | `multi_horizon_strategy: null # OPEN D-013`, `tuning_protocol: null # OPEN D-013`, `seed: null # OPEN D-005`, although D-013 and D-005 are resolved and implemented in code |

---

## 11. Discrepancies and contradictions discovered

| # | Discrepancy | Sources in conflict | Severity | Effect on results |
|---|---|---|---|---|
| X-1 | Production serving data **is loaded**, but README, CHANGELOG, `deployment.md` and the `1a07bda` commit message say it is pending | live Neon vs docs | Medium (documentation) | none |
| X-2 | Committed `neon_validation.json` is from 2026-10-04 (pre-final-phase) | file vs live Neon | Medium (record-keeping) | none; the read-only re-verification passes |
| X-3 | Ingestion counts are documented as a replica rehearsal; the production load is unrecorded. Counters reconcile exactly (2× per the dry-run plus commit). | docs vs `pg_stat_user_tables` | Low | none |
| X-4 | `deployment.md` §0 says live tests 13/13; §0a and the brief say 16 | same file | Low | none |
| X-5 | `resume_evidence_pack.md` quotes sim-1.0 numbers with no banner, and frames Regime A as "causal" | vs `results_final_phase.md` / methodology §19.4 | Medium (if reused externally) | none |
| X-6 | `results.md` sim-1.0 RQ4–RQ5 numbers (banner present); DRI counts differ by 1 series | vs serving data | Low | none |
| X-7 | `final_results.json` still carries sim-1.0 values and is not marked superseded | vs `final_phase_summary.json` | Low | none |
| X-8 | CHANGELOG "86/86 model hashes" is not evidenced by a committed artifact (the registered run used the cache) | CHANGELOG vs `quantile_extension_report.json` | Low | none (output parity on 700,000 values is evidenced) |
| X-9 | "At most 6.4%" crossing applies to the final fit; the dev fit reaches 9.3% | report wording vs report data | Low | none |
| X-10 | 8 of the "56 new models" are bit-identical to forecast-1.0 models | brief/report wording vs hashes | Informational | none (by design) |
| X-11 | Config placeholders `null # OPEN D-013/D-005` remain although the decisions are resolved | configs vs decision log | Low | none (values live in code) |
| X-12 | Owner-reported validate PASS and live 16/16 are not recorded in the repository | owner statement vs repository | Low | none |
| X-13 | Local `origin/main` ref was stale (`42d73a7`) at session start; the session branch is `claude/charming-hopper-1ula16` (same commit as `main`) | environment | Informational | none |
| X-14 | The session's `NEON_*` environment variables point to an unrelated database (`bfpa`) | environment vs project | Informational | none (not used) |
| X-15 | `results_final_phase.md` §8 says "Between 40.1% and 56.9% of daily orders differ materially in the main experiment". That is the external-holdout range only; the Regime B internal test reaches 45.1%–63.2%. | report wording vs grid | Low | none |

**No numerical result was found to disagree between any two authoritative final-phase sources** (grid, tables, report, summary JSON, serving parquet and Neon).

---

## 12. Limitations (supported by the project)

1. **True demand on natural stockout days is unobservable.** Recovery is validated by controlled masking of observable days (which hides demand independently of its level) and by ρ_DS. Neither is perfect ground truth for natural stockouts (methodology §2; problem statement).
2. **Regime B uses recovered evaluation demand as the common realized-demand proxy** on natural stockout days. It is the same signal the recovered pipeline learns from, so the Regime B ΔNTC% (+8.6% to +38.2%) is **upper-leaning** (L-5; `results_final_phase.md` §8, §10).
3. **Regime A is a small, selected reference subset.** It has 120 of 5,000 series, with 33.5% prior stockout days against 44.8% for the cohort. Its intervals are wider; it is not evidence about natural stockouts. Its artificial-censoring variants are controlled scenarios (L-6).
4. **No absolute monetary savings.** Units are normalized, with no prices or costs. All economics are relative, counterfactual and scenario-based (L-2, A-014).
5. **One retailer, one quarter, one frozen cohort, one recovery method, one forecasting framework** (L-1, §19.8).
6. **Forecast accuracy ≠ business value.** Recovery did not lower forecast error (external WAPE 33.1% → 33.2%; internal 33.9% → 34.4%). The value comes from re-centring (bias −9.7% → +0.8%), which raises orders, cuts lost sales and adds spoilage.
7. **Quantile coverage differences are centring effects.** Against stockout-free days, recovered quantiles sit 7–10 pp above nominal; against reconstructed demand, raw quantiles sit about 14 pp below. Neither scoring target is neutral.
8. **Simulation assumptions:**
   - open loop: forecasts use dataset history, not the simulator's own censored sales (L-3);
   - zero initial stock with a 7-day burn-in;
   - FEFO;
   - daily review;
   - no perfect-information benchmark (D-028).
9. **Shelf life (1/3/5/7 days) and lead time (1 day in the primary grid; 2 days as a secondary sensitivity) are scenarios, not observed facts** (L-4).
10. **Hourly recovery is weak.** Hourly WAPE is about 113% even for the selected method; only daily totals are accurate. The 90% conformal intervals under-cover (87.0%).
11. **Recovery selection depends on the masking protocol.** GBM learns the natural MNAR coupling that demand-independent masking does not reproduce (`results.md` RQ2).
12. **Segment heterogeneity (volume tier, stockout tier, category, recovery confidence) is reported as point estimates without CIs.** Some segments are very small (for example, Regime A High stockout tier, 13 series).
13. **Per-series REV is unstable** when a series' raw cost is near zero (min −74,334). Portfolio-pooled ΔNTC% is the valid summary.
14. **Decision quantiles are post-processed for non-crossing** (≤ 6.42% of final-fit forecasts, mean shift ≤ 0.0006).
15. **No multiple-testing correction** over the predefined grid (by design).
16. **Generalization** to other retailers, periods, assortments, cost structures or closed-loop operation is not established.

---

## 13. Reproducibility verdict

| Element | Committed? | Verified in this audit |
|---|---|---|
| Fixed seeds and configuration hashes | yes (registry, configs, code) | yes |
| Frozen cohort | yes (members, manifest, hash) | hash recomputed |
| Temporal split | yes (code + profile) | yes |
| Model metadata and hashes | yes (`model_versions`, report hashes) | counts and ID parity |
| Recovery checkpoints | yes | hash-protected |
| Forecast model binaries | no (deterministic rebuild with hash checks) | not rebuilt |
| Raw dataset | no (public, pinned, SHA-256 verified on download) | manifest only |
| Experiment IDs and registry | yes | yes |
| Report generation | yes | **byte-identical** |
| Serving-table packaging | yes | **byte-identical** |
| Daily trajectories (~73 MB) | no; replay script and inputs committed | **Regime B replay exact** (independent simulator) |
| Regime A daily trajectories | no; not replayable without the dataset and models | totals and bootstrap verified |
| Database migrations, ingestion, validation | yes | schema and data verified against production |
| Decision log and methodology | yes | read |

**Verdict:** the results are reproducible.

- From committed artifacts alone, every reported number, table, figure, serving table and Regime B daily order regenerates exactly.
- From the pinned public dataset, the full chain can be re-run with the committed scripts and seeds.
- The model-training steps were not re-executed in this audit; this was not necessary to verify results.
- The only reproduction gap is Regime A daily trajectories, which need a re-run with the dataset (not required by D-038).

---

## 14. What remains before the project is fully complete

**A. Research/modelling work remaining**

- **None required.** All five phases are executed, frozen and verified.
- Governance only: owner sign-off on the four flagged decisions D-022, D-035 and D-036, and closure of D-021 (superseded). None changes a result.

**B. Data/database work remaining**

- **None required.** Production holds the complete, validated final data with Phase 1–3 and HITL rows preserved.
- Record-keeping: run `python scripts/validate_neon.py` (owner, with `.env`), and commit the refreshed `artifacts/reports/neon_validation.json` together with a note recording the production load (date, 144,921 / 283,166 / 0 / 672,382).

**C. Documentation/report work remaining**

1. `README.md` status rows 10–11: Neon now holds sim-1.1. Update the Streamlit status after verification.
2. `CHANGELOG.md` and `docs/deployment.md` §0/§0a: replace "serving-data load pending" with the production load record; correct "13/13" to the 16 live tests.
3. `docs/resume_evidence_pack.md`: update the sim-1.0 values to sim-1.1, update the registry count (10), and re-frame Regime A as a reference. Alternatively, add a superseded banner.
4. `docs/professor_results_summary.md` / `results_to_model_testing.md` (+ PDFs): if they are used as final deliverables, add the final-phase results or point to `results_final_phase.md`.
5. `artifacts/reports/final_results.json`: mark it superseded by `final_phase_summary.json`, or regenerate it.
6. `configs/forecasting.yaml`: the stale `null # OPEN` placeholders (cosmetic).
7. *(Optional)* `docs/results.md` already carries a banner; regeneration is optional.

**D. Streamlit work remaining**

1. Confirm that the Streamlit Cloud app is deployed from `main` at `1a07bda`, with Python 3.11 and `DATABASE_URL` set to the **`ldr_app`** role in Secrets (never the owner URL).
2. **Reboot** the app so that per-process table caches drop any pre-final-phase data.
3. Verify the sidebar shows "Live data: Neon PostgreSQL".
4. Walk all 11 views on Neon, especially view 11 (ordering ledger, business-value grid, quantile check) and views 05, 06, 08 and 09.
5. Check that headline numbers match `results_final_phase.md`: reference cell +25.9% [24.6, 27.1]; 20/20, 20/20, 12/8/0.
6. Verify that the HITL save works and that the existing 3 decisions remain visible in view 10.

**E. Deployment work remaining**

- Streamlit Community Cloud deployment and secret configuration, as in D (status unknown from repository evidence: the README says "Cloud deploy needs owner sign-in").
- No database deployment work remains.

**F. Testing/validation work remaining**

1. Re-run `LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py` as part of Streamlit verification, and keep the output. Note that the HITL test inserts and then deletes one production row, and advances the `manager_decisions` id sequence.
2. A real-browser visual check of the deployed app (no browser test exists in the repository).
3. *(Optional)* `tests/integration/test_upgrade.py` against a throwaway PostgreSQL database (3 tests; currently skipped).

**G. Optional improvements (not required)**

- Commit a log of the forecast-1.0 rebuild that supports the "86/86 model hashes" claim.
- Verify the Power BI exports.
- Regenerate the PDFs with the DemandLens title.

**H. Nothing required / already complete**

- Phases 0–5 (research questions, methodology, data validation, cohort, split, recovery, forecasting, quantile extension, Newsvendor layer, rolling simulation, business value, bootstrap).
- Final-phase report (14 tables, 7 figures).
- Serving-table packaging.
- Neon schema (001–003) and full data load.
- Offline test suite and lint.

---

## 15. Final determinations

**Overall completion: 78% of in-scope components (60/77) are COMPLETED — VERIFIED.** The figure is a simple, unweighted count of the 77 in-scope rows in the master table (§3); it is not an effort estimate. The rows that are not green are 10 🟡 (owner reviews, records or optional checks), 3 🟠 (documents that need updating) and 4 🔴 (committed validation report, resume evidence pack, Streamlit Cloud deployment verification, real-browser check). Restricted to research/analysis and database-content components, 52/56 (93%) are verified; the remaining 4 are governance or record items (P0-03, P3-05, P5-10, DB-13).

**Phase status:**

| Category | Phases |
|---|---|
| **Completed phases** | Phase 0 (design), Phase 1, Phase 2, Phase 3, Phase 4, Phase 5, final report and packaging, Neon database content and schema |
| **Partially completed** | Documentation currency (README, CHANGELOG, deployment.md, resume evidence pack, professor summary, stale JSON reports); live-Neon and validation records (performed per the owner, not committed) |
| **Not completed** | Streamlit Cloud deployment verification (intentionally deferred); committed final Neon validation report |
| **Critical blockers** | **None** |
| **Non-critical outstanding items** | §14 A (governance), B (record), C1–C7, F2–F3 |

**Answers to the closing questions:**

- **Is the research methodology complete?** Yes. Methodology v2 and the §19 addendum are frozen; every specified component is implemented and executed.
- **Are the results reproducible?** Yes (§13). Regeneration is byte-identical for the report and packaging, the simulation replay and bootstrap are exact, and the frozen hashes match.
- **Is the production database complete?** Yes. Content, schema, parity, privileges, Phase 1–3 preservation and HITL preservation are verified read-only. Only the committed validation *record* is out of date.
- **Is the project ready to move to Streamlit verification?** **Yes.**
- **Is there any reason to rerun Phases 1–5?** **No.** No inconsistency was found between code, artifacts, reports and the database, and re-running recovery or forecasting would overwrite frozen artifacts.
- **Is there any known data integrity issue?** **No.** The two dataset anomalies (non-positive discounts; partial-hour stockouts) are documented and handled by design. Database parity is exact.
- **Is there any known methodology deviation from the frozen specification?** **No** (§8). Four implementation choices await owner sign-off, and the brief's checklist wording differs from the frozen specification on expiry timing, which is equivalent.

**Final answer: YES.** The research/analysis pipeline is complete and independently verified. No research, modelling, simulation or database-content work remains. Besides Streamlit and deployment verification, the only remaining items are documentation and record-keeping updates and owner sign-offs (§14 A–C), none of which affects any result. It is safe to proceed to Streamlit verification.

---

## Appendix — Evidence used

- **Git:** `git log`, `git ls-remote`, ancestry checks of all remote branches, `git diff 42d73a7..1a07bda` (stat and Phase 1–3 paths), `git show 3b17426:docs/research_questions.md`, commit messages of `1a07bda`.
- **Documents:** `docs/research_questions.md`, `research_problem.md`, `methodology.md` (all), `decision_log.md`, `assumption_register.md`, `results_final_phase.md`, `results.md`, `deployment.md`, `research_log.md`, `README.md`, `CHANGELOG.md`, `decision_evidence/D-001`, `data_quality_report.md`. Relevant sections of `resume_evidence_pack.md` and `professor_results_summary.md`.
- **Artifacts:**
  - manifests: `dataset_manifest.json`, `frozen_phase1_3.json`;
  - cohort: `cohort_manifest.json`, `cohort_members.csv`, `representativeness.json`, `size_selection.json`;
  - profiling: `profile.json`;
  - recovery: `recovery_report.json`, `selection.json`;
  - forecasting: `forecast_report.json`, `forecast_display.parquet`, `quantile_extension_report.json`, `quantile_extension_eval.csv`, `newsvendor_quantiles_{display,h1}.parquet`;
  - simulation: `business_value_grid.csv`, `series_results_L1.parquet`, `whatif_inputs.parquet`, `daily_orders_reference.parquet`, `simulation_report.json`;
  - reports: `final_phase_summary.json`, tables t1–t12, `final_results.json`, `neon_validation.json`;
  - registry: `experiments.jsonl`, `supersessions.json`;
  - serving tables: `artifacts/app/*.parquet` (24).
- **Code:** `src/ldr/data/splits.py`, `cohort/selection.py`, `recovery` (selection flow in `scripts/run_recovery.py`), `forecasting/models.py`, `inventory/policy.py`, `simulation/simulator.py`, `economics/value.py`, `database/{connection,validate,ingest}.py`, `app/{data,whatif,story}.py`, `app/streamlit/Home.py` and views, `scripts/export_daily_trajectories.py`, `scripts/run_quantile_extension.py`, `db/migrations/001–003`, `tests/integration/test_neon.py`, `test_upgrade.py`.
- **Executions (scratch only):**
  - pytest (179 collected; 160 passed, 19 skipped);
  - ruff;
  - `write_final_phase_report.py` and `package_results.py` in a clone (diffed);
  - independent bootstrap, simulator replay, metric recomputation, cohort-hash recomputation and frozen-hash verification.
- **Neon (read-only SQL via the Neon API on project `falling-sunset-49640331`, database `ldr`):** `describe_project`, `schema_migrations`, exact counts of all tables, 19 column sums, ID-set md5 hashes, `pg_constraint`, `pg_indexes`, `pg_roles`, `has_table_privilege` / `has_schema_privilege`, `information_schema.columns`, `pg_stat_user_tables`, `manager_decisions`, `decision_history`, `app_metadata`.
