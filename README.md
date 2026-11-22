# DemandLens — Demand Recovery & Inventory Decision Intelligence

*Latent Demand Recovery & Perishable Inventory Decision Analytics*

**Research title:** From Censored Sales to Better Orders: Quantifying the Business Value of Latent
Demand Recovery in Perishable Retail Inventory Decisions

| | |
|---|---|
| Project owner | Charvi Adita Das |
| Institution | BITS Pilani, Dubai Campus: 3rd year, 1st semester Design Project |
| Supervisor | Prof. Suyash Shukla |
| Dataset | FreshRetailNet-50K v1.0 (Wang et al., arXiv:2505.16319; CC BY 4.0), revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e` |
| Repository | `CharviAditaDas/latent-demand-recovery` (private; `main` is the source of truth). DemandLens is the display name; the repository, the `ldr` package, experiment/cohort IDs, the Neon project and table names keep their technical identifiers. |

> **Primary question.** Does latent-demand recovery from censored retail sales change replenishment
> decisions and create measurable business value in perishable retail inventory?

```
FreshRetailNet-50K ─▶ population profiling ─▶ frozen cohort (automated, 5k–9k)
   ─▶ demand recovery (seasonal profile · Tobit · GBM; controlled masking; ρ_DS; conformal)
   ─▶ parallel raw vs recovered LightGBM 7-day quantile forecasts (+ decision quantiles Q20/Q33.3/Q66.7/Q80)
   ─▶ rolling daily Newsvendor orders ─▶ FEFO perishable simulation (Regimes A and B)
   ─▶ normalized business value (NTC, ΔNTC%, paired bootstrap) ─▶ Neon PostgreSQL ─▶ Streamlit decision support
```

Results:
- **[docs/results_final_phase.md](docs/results_final_phase.md)**: the final phase (ordering decisions, perishable simulation,
  business value, statistical analysis), generated from the result artifacts. Tables and figures are in
  `artifacts/reports/final_phase/`.
- **[docs/results.md](docs/results.md)**: the RQ1–RQ5 summary as of 2026-09-30. Its RQ1–RQ3 sections are the frozen Phase 1–3
  results; its RQ4–RQ5 numbers come from the superseded sim-1.0 run.
A verified, source-traced summary of every result is in **[docs/resume_evidence_pack.md](docs/resume_evidence_pack.md)**.
All economics are *normalized, relative, counterfactual and scenario-based* and never AED/USD.

## Status

**Project status (2026-11-22): closed.** Research and final-phase analysis complete; Neon production serving data loaded and
verified; final UAT complete (317/317 cases, 40/40 scenario cells, 11/11 live Streamlit sections) on build `7781d97` (v0.2.0); temporary
UAT records removed, production `manager_decisions` and `decision_history` empty. Closure record:
[docs/uat_closure_2026-11-22.md](docs/uat_closure_2026-11-22.md).

| Phase | Output | Status |
|---|---|---|
| 0 Repository and infrastructure integrity | strict provenance, pinned deps, CI, methodology v2 | done |
| 1 Dataset acquisition and verification | `artifacts/manifests/dataset_manifest.json` | done |
| 2 Population profiling | `artifacts/reports/profiling/`, `docs/decision_evidence/` | done |
| 3 Automated cohort | `artifacts/cohort/` (COH-5000-7f0b57bf) | done |
| 4 Controlled demand recovery | `artifacts/recovery/`, checkpoints | done |
| 5 Parallel forecasting (forecast-1.0, frozen) | `artifacts/forecast/forecast_report.json` | done, frozen |
| 5b Decision-quantile extension (forecast-1.1) | `artifacts/forecast/quantile_extension_*`, `newsvendor_quantiles_*` | done (final phase) |
| 6–8 Rolling Newsvendor, simulation, value (sim-1.1) | `artifacts/simulation/` | done (final phase; supersedes sim-1.0) |
| 9 Result packaging | `artifacts/app/` (serving tables) | done |
| 10 Neon | project `latent-demand-recovery` (free); `db/migrations/`, ingestion, validation | sim-1.1 / forecast-1.1 serving data loaded and validated (migrations 001–003; 1,100,469 rows in 24 serving tables; see `docs/deployment.md`); integrity re-verified after UAT cleanup (2026-11-22); HITL tables empty |
| 11 Streamlit | `app/streamlit/` (11 pages) | deployed on Streamlit Community Cloud from `main`; live Neon connection verified; all 11 pages passed the final acceptance test (2026-11-15, `c542daa`); final UAT closed on 2026-11-22 (build `7781d97`: 11/11 live sections, live manager-decision save and persistence verified, then cleaned up): [docs/uat_closure_2026-11-22.md](docs/uat_closure_2026-11-22.md) |
| 12 Power BI exports | `artifacts/powerbi/`, `docs/powerbi.md` | refreshed |
| 13 Final-phase report artifacts | `docs/results_final_phase.md`, `artifacts/reports/final_phase/` | done |

## Reproduce

```bash
python -m venv .venv && .venv\Scripts\activate          # Python 3.11+ (CI: 3.11)
pip install -r requirements-dev.txt && pip install -e .
python scripts/download_dataset.py        # pinned HF revision -> dataset folder (SHA-256 verified)
python scripts/verify_dataset.py          # manifest + registry record
python scripts/profile_dataset.py         # Phase 2
python scripts/build_cohort.py            # Phase 3 (seed 1000)
python scripts/write_population_evidence.py
python scripts/run_recovery.py            # Phase 4 (seeds 2000-2004, 3000)
python scripts/run_forecasting.py         # Phase 5, forecast-1.0 (seeds 4000+)
python scripts/run_quantile_extension.py  # decision quantiles, forecast-1.1 (verifies forecast-1.0 first)
python scripts/run_simulation.py          # Phases 6-8, sim-1.1 (seeds 3100+, 7000)
python scripts/package_results.py         # Phase 9
python scripts/export_powerbi.py          # Phase 12
python scripts/write_final_phase_report.py  # docs/results_final_phase.md, tables, figures
python scripts/export_daily_trajectories.py --out trajectories.parquet   # optional: every daily order of every cell
python scripts/ingest_neon.py             # Phase 10 (needs DATABASE_ADMIN_URL in .env; --upgrade on a loaded database)
streamlit run app/streamlit/Home.py       # Phase 11
```

Final phase only: Phases 1–5 (forecast-1.0) are frozen and need not be re-run. `run_quantile_extension.py` restores the recovered-demand
signal from the committed artifact, rebuilds the forecast-1.0 working cache if it is absent, and verifies it against the committed
model hashes before training anything new. Do not re-run `run_recovery.py` or `run_forecasting.py`: they would overwrite frozen artifacts.

Laptop safety: every script caps native threads (`LDR_MAX_THREADS`, default 4; the runs used 3),
uses a RAM guard, and processes data in chunks. The full pipeline peaks below 2 GB of RAM.

## Repository map

| Path | Purpose |
|---|---|
| `docs/methodology.md` | Frozen methodology v2 (owner directive 2026-10-01) with the final-phase addendum §19 (owner directive 2026-11-14) |
| `docs/decision_log.md`, `docs/assumption_register.md` | Every decision and assumption, with status |
| `docs/decision_evidence/` | Data-derived evidence (split, encoding, observability, tiers, completeness, category field, seeds) |
| `docs/metrics/decoupling_score.md` | ρ_DS, verified against the paper and the official code |
| `src/ldr/` | `data`, `cohort`, `recovery`, `forecasting`, `inventory`, `simulation`, `economics`, `evaluation`, `experiments`, `database`, `app` |
| `scripts/` | Phase entry points (above) |
| `tests/` | unit, leakage, simulation, integration, data_quality |
| `artifacts/` | Compact committed outputs, registry, checkpoints, serving tables, Power BI exports |
| `db/migrations/` | PostgreSQL schema for Neon |
| `app/streamlit/` | Decision-support application: `Home.py` router, `views/` (11 pages: Story, Decision, Evidence), `assets/` |

## Provenance
Every run appends to `artifacts/registry/experiments.jsonl` with the dataset revision and checksum,
cohort id and hash, seeds, model, recovery, forecast and simulation versions, scenario, assumptions
version and commit. A run is **clean** only if no code or config file is modified, untracked,
deleted or ignored relative to that commit.

See [CITATION.md](CITATION.md) for citations.
