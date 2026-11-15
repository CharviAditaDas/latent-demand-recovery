# DemandLens — Architecture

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
                                   Streamlit Community Cloud: 11-page decision support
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
| `app` | `data` repository (Neon or artifacts), `ui` design system (tokens, cards, charts, tooltips), `story` (narrative derived from the served results), what-if (reuses the research simulator) |

The app contains **no research computation**. The what-if simulator calls `ldr.simulation.simulate`,
the same validated engine, on one store-SKU and 14 days, and a test asserts that it reproduces the
research results exactly.

## Application layout (`app/streamlit/`)

`Home.py` is the entry point. It applies the theme, the logo and the live-data status, then routes with
`st.navigation` to eleven views in `views/`, grouped as the decision story runs:

| Section | Views |
|---|---|
| Story | 01 Executive Summary · 02 The Problem · 03 Demand Recovery · 04 Forecast Impact · 05 Decision & Value |
| Decision | 06 Scenario Lab · 07 Where Should We Act? · 08 Decision Room |
| Evidence | 09 Methodology & Evidence · 10 Audit & Reproducibility · 11 Ordering & Final Results |

Every number and every headline is read from the serving tables or the research reports at runtime.
`ldr.app.story` turns them into sentences, such as the significance counts and bias direction, so the
narrative cannot drift from the results.
