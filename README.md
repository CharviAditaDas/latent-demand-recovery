# From Censored Sales to Better Orders

**Quantifying the Business Value of Latent Demand Recovery in Perishable Retail Inventory Decisions**

| | |
|---|---|
| Project owner | Charvi Adita Das |
| Institution | BITS Pilani, Dubai Campus — 3rd year, 1st semester Design Project |
| Supervisor | Prof. Suyash Shukla |
| Dataset | FreshRetailNet-50K v1.0 (Dingdong-Inc), revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e`, CC BY 4.0 |
| Repository status | **Private.** `main` is the only authoritative branch. |

---

## The question

When a perishable SKU stocks out, recorded sales understate what customers wanted.
Forecasts trained on those censored sales inherit the bias. Orders placed from those
forecasts inherit it too. This project tests, end to end, whether **recovering latent
demand** changes replenishment decisions and produces **measurable business value**
under defined inventory and relative-cost conditions.

```
CENSORING  →  RECOVERY  →  FORECAST  →  DECISION  →  BUSINESS VALUE
   RQ1          RQ2          RQ3          RQ4          RQ4 / RQ5
```

A negative result is a valid result (see `docs/methodology.md` §Negative results).

## Repository map

| Path | Purpose |
|---|---|
| `docs/` | Frozen methodology, research questions, assumption register, protocols, policies |
| `configs/` | YAML configuration for each pipeline stage (the only place parameters live) |
| `src/ldr/` | Python package (`ldr` = latent demand recovery): data, cohort, recovery, forecasting, inventory, simulation, evaluation, economics, experiments, utils |
| `scripts/` | Entry points: download, verify, profile, build cohort, run stages, export |
| `tests/` | unit, integration, leakage, simulation, data_quality |
| `artifacts/` | Compact committed outputs: manifests, reports, metrics, small model checkpoints |
| `db/` | PostgreSQL / Neon schema and migrations (not yet connected) |
| `app/streamlit/` | Decision-support application (not yet deployed) |

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
pip install -e .

# Download + verify the frozen dataset (≈115 MB; writes only to LDR_DATASET_DIR)
python scripts/download_dataset.py
python scripts/verify_dataset.py
```

The raw dataset is **never** committed. See `docs/reproducibility.md`.

## Phase status

| Phase | Scope | Status |
|---|---|---|
| 0 | Architecture, environment, methodology freeze | complete (open decisions in decision_log) |
| 1 | Dataset acquisition, profiling, data quality, cohort | acquisition VERIFIED; profiling next |
| 2 | Controlled masking + demand recovery | not started |
| 3 | Raw vs recovered forecasting | not started |
| 4 | Newsvendor + perishable simulation + economics | not started |
| 5 | Decision-support application | not started |
| 6 | Robustness, sensitivity, final validation | not started |

Open methodological decisions are listed in `docs/decision_log.md`. They must be approved before the phases that depend on them.

## Key documents

- `docs/research_problem.md`, `docs/research_questions.md`: what is being asked
- `docs/methodology.md`: the frozen research design
- `docs/assumption_register.md`: every non-observed assumption, with its status
- `docs/experiment_protocol.md`, `docs/experiment_registry.md`: how runs are defined and recorded
- `docs/validation_rules.md`: the checks each phase must pass
- `docs/computation_policy.md`: remote-first compute and laptop thermal safety
- `docs/dataset_manifest_spec.md`: what the dataset manifest must contain

## Citation of the dataset

FreshRetailNet-50K: A Censored Demand Dataset with Stockout Interventions for
Inventory-Aware Forecasting in Fresh Retail. Dingdong-Inc, 2025. CC BY 4.0.
