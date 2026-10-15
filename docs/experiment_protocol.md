# DemandLens — Experiment Protocol

## Phase gates

| Phase | Scope | Gate artefacts |
|---|---|---|
| 0 | Architecture, environment, methodology freeze | Docs, configs, skeleton; commit + push |
| 1 | Acquisition, profiling, data quality, cohort | dataset_manifest.json; data_quality_report / log; exclusion_log; population profile; cohort manifest + representativeness report |
| 2 | Masking library + 3 recovery methods | Episode library stats; masking manifests (5 seeds); recovery metrics; conformal calibration metadata |
| 3 | Raw vs recovered LightGBM (7-day, 5 quantiles) | Forecast metrics by horizon/tier/intensity; divergence and materiality report |
| 4 | Newsvendor + FEFO simulator, Regimes A and B, NTC | Simulation results grid; economics report |
| 5 | Streamlit decision-support app, DB schema, exports | App, migrations, Power BI exports |
| 6 | Robustness and sensitivity; final validation | Sensitivity grids; final experiment registry; final report |

Each gate requires: implementation complete, targeted tests passing, a research
artefact, validation evidence, the configuration recorded, a commit, a push to `main`,
and updated documentation.

## Experimental factors

| Factor | Levels | Source |
|---|---|---|
| Demand signal | raw, recovered (primary recovery model selected on validation) | Spec §13 |
| Recovery method | seasonal-profile, Tobit, GBM | Spec §9 |
| Masking replication | r = 0…4 | Spec §10 |
| Cu/Co (CR) | 0.25 (0.20), 0.5 (0.3333), 1 (0.50), 2 (0.6667), 4 (0.80) | Spec §16 |
| Shelf life | 1, 3, 5, 7 days | A-002 |
| Lead time | 1 day primary; alternatives in Phase 6 | A-001 |
| Regime | A (known-demand replay), B (reconstructed-demand counterfactual) | Spec §17–18 |
| Volume tier | per D-004 | RQ5 |

## Test-set isolation

1. Split boundaries (D-001) are frozen in `configs/data.yaml` before any modelling.
2. Code that reads test rows is gated by an explicit `allow_test=True` flag. This flag
   is permitted only in `src/ldr/experiments/final_evaluation.py` and only after the
   selection freeze.
3. A **selection freeze** record (the chosen recovery model, hyperparameters, conformal
   thresholds and materiality threshold) is committed **before** the first test run.
   The test run records the freeze commit hash.
4. Leakage tests (`tests/leakage/`) assert that no feature at time t depends on data after t.

## Evaluation order

1. RQ1 censoring profile (TRAIN/VAL descriptive; the test period is described only at the end).
2. RQ2 recovery on validation masking (5 replications), then the frozen test masking (fixed seed).
3. RQ3 forecasts on identical origins and identical eligibility masks.
4. RQ4 simulation for Regime A on observable trajectories and Regime B on D_eval.
5. RQ5 heterogeneity across volume tiers and Cu/Co.

## Reporting

- Point estimates with variability: spread across masking replications, and bootstrap
  CIs over series where applicable.
- Statistical and operational improvements are reported separately.
- Negative and null results are reported with the same prominence as positive ones.
