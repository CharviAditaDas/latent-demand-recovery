# Architecture

```
Hugging Face (pinned revision) ──download + SHA-256──▶ dataset folder (laptop, authorized) / remote temp
                                                         │
             research engine (src/ldr, scripts/*) ◀──────┘  chunked Polars/NumPy, ≤3 threads, RAM guard
   profiling → cohort → recovery → forecasting → decisions → simulation → economics
                                                         │ validated compact outputs + registry
                                                         ▼
                                   GitHub main: artifacts/ (serving tables, reports, checkpoints)
                                                         │ scripts/ingest_neon.py (COPY)
                                                         ▼
                                   Neon PostgreSQL (free): compact serving tables + HITL log
                                                         │ read-only (+ manager decisions)
                                                         ▼
                                   Streamlit Community Cloud: 10-page decision support
                                   (offline fallback: committed serving tables)
                                                         │
                                   Power BI: artifacts/powerbi/*.csv (supporting)
```

## Package layout (`src/ldr/`)

| Module | Responsibility |
|---|---|
| `data` | acquisition, manifest, splits (D-001), profiling, cohort cube |
| `cohort` | ABC and natural-break tiers; stratified systematic sampling; size and representativeness criteria |
| `recovery` | features (leakage-safe), three methods, empirical masking, conformal, engine, checkpoints |
| `forecasting` | daily features, direct quantile LightGBM, isotonic correction, divergence |
| `inventory` | Newsvendor critical ratio and order quantity |
| `simulation` | vectorized FEFO batch simulator with invariant checks |
| `economics` | NTC, REV, operational metrics, bootstrap |
| `evaluation` | WAPE/WPE/MAE, ρ_DS |
| `experiments` | registry with strict provenance |
| `database` | connection (env or Streamlit secrets), migrations, ingestion |
| `app` | repository (Neon or artifacts), UI helpers, what-if (reuses the research simulator) |

The app contains **no research computation**. The what-if simulator calls `ldr.simulation.simulate`,
the same validated engine, on one store-SKU and 14 days, and a test asserts that it reproduces the
research results exactly.
