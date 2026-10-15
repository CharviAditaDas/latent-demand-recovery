# DemandLens — Experiment Registry Specification

Every result in this repository must be traceable to a registry record. There are **no
results without metadata**.

## Storage

- `artifacts/registry/experiments.jsonl` holds one JSON object per run. It is
  append-only and committed.
- Result files live under `artifacts/metrics/<experiment_id>/` or
  `artifacts/reports/<experiment_id>/`, referenced by `results_location`.
- Code: `src/ldr/experiments/registry.py`.

## Record schema

| Field | Type | Description |
|---|---|---|
| experiment_id | str | `EXP-<phase>-<yyyymmddThhmmss>-<config_hash[:8]>` |
| phase | int | 0–6 |
| stage | str | e.g. `profiling`, `masking`, `recovery`, `forecast`, `simulation` |
| dataset_revision | str | HF revision SHA |
| dataset_checksum | str | SHA-256 of train and eval (joined) |
| cohort_id | str \| null | e.g. `COH-7000-20260926` |
| cohort_hash | str \| null | SHA-256 of sorted member IDs + cohort config |
| seed | int | Primary seed of the run |
| recovery_model | str \| null | `seasonal_profile` \| `tobit` \| `gbm` |
| recovery_version | str \| null | Semantic version of the recovery code/config |
| forecast_model | str \| null | e.g. `lightgbm_quantile` |
| forecast_version | str \| null | |
| masking_version | str \| null | Library + masking config hash |
| simulation_version | str \| null | Simulator version |
| lead_time | int \| null | days |
| shelf_life | int \| null | days |
| Cu | float \| null | |
| Co | float \| null | |
| CR | float \| null | Cu / (Cu + Co) |
| demand_signal | str \| null | `raw` \| `recovered` |
| regime | str \| null | `A` \| `B` |
| config_hash | str | SHA-256 of the canonical resolved config |
| run_timestamp | str | ISO-8601 UTC |
| code_commit | str | `git rev-parse HEAD` at run time (dirty flag appended if uncommitted) |
| execution_env | str | `local` \| `remote` |
| results_location | str | Repo-relative path |
| status | str | `completed` \| `failed` \| `superseded` |
| notes | str | Free text |

## Rules

1. The config hash is computed over the **resolved** configuration (defaults merged, keys sorted).
2. Runs from a dirty working tree are marked `code_commit = <sha>+dirty` and may not be used for final results.
3. Final-evaluation runs must reference the selection-freeze commit (see `experiment_protocol.md`).
