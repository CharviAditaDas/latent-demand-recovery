# DemandLens — Computation and Laptop Thermal-Safety Policy

This is a hard requirement. Laptop safety takes precedence over finishing any computation.

## Hardware (detected 2026-09-26)

| Component | Detail |
|---|---|
| CPU | Intel Core Ultra 7 255U (14 logical processors, a low-power U-series part) |
| RAM | 15.5 GB |
| GPU | Intel Graphics (integrated) |
| NPU | Intel AI Boost (present, status OK) |
| Disk free | ≈ 675 GB |

## Where work runs

| Workload | Location |
|---|---|
| Docs, configs, code editing, git | Laptop |
| Dataset download (≈115 MB) and SHA-256 verification | Laptop (light I/O; explicitly requested by the owner) |
| Small targeted unit tests on synthetic data | Laptop |
| Full-population profiling, cohort sensitivity, masking, recovery, forecasting, conformal calibration, simulation, sensitivity analysis | **Remote**: Claude Code cloud sessions (A-018) |

Remote sessions clone the private repo, download the pinned revision from Hugging Face,
verify the SHA-256 values against `artifacts/manifests/dataset_manifest.json`, run the
job, and commit **compact** outputs to `main`. Temporary remote files are disposable.

If remote execution is unavailable for a required heavy task, **do not fall back to the
laptop automatically**. Report the following and ask first: what needs to run, why
remote is unavailable, the estimated CPU, RAM and time, the expected thermal impact,
and any safer alternatives.

## Local guardrails (enforced by `src/ldr/utils/resources.py`)

1. Estimate load and RAM before running anything non-trivial.
2. Thread caps: `LDR_MAX_THREADS` (default 4 of 14) applied to `POLARS_MAX_THREADS`,
   `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and LightGBM `num_threads`.
3. No unrestricted multiprocessing. Only one heavy job at a time.
4. RAM ceiling: `LDR_MAX_RAM_GB` (default 9 GB). Guarded jobs abort cleanly above it.
5. Prefer lazy/streaming Polars and DuckDB, and avoid pandas materialization of the full dataset.
6. Stop on signs of thermal stress, throttling, memory pressure or instability.

## NPU policy

The Intel NPU is used only where the framework genuinely supports it (for example
OpenVINO or ONNX Runtime with an NPU execution provider), where the workload benefits,
and where reproducibility is not compromised. LightGBM, Polars, DuckDB, statistical
models and the inventory simulator are CPU workloads. **No NPU acceleration is claimed
unless it is measured and documented** (workload, framework, execution provider,
whether the NPU was actually used, and the speed-up). At present no project workload
is expected to use the NPU.

## Storage policy

- The only local data location is the DATASET folder given in `configs/data.yaml`.
- There are no other local data or model caches. The Hugging Face cache is disabled
  for the download (files are written directly to the dataset folder).
- The local git clone sits next to DATASET. It contains code and compact artifacts only.
