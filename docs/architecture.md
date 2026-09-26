# Architecture

```
 Hugging Face (pinned revision)
          │  download + SHA-256 verify
          ▼
 ┌──────────────────────────┐        ┌───────────────────────────────┐
 │ Laptop: DATASET folder   │        │ Remote: Claude Code cloud     │
 │ (owner's frozen copy)    │        │ session (temporary copy)      │
 └──────────────────────────┘        └──────────────┬────────────────┘
                                                    │ heavy pipeline
                                                    ▼
      src/ldr: data → cohort → recovery → forecasting → inventory/simulation → economics
                                                    │ compact, validated outputs
                                                    ▼
                                   GitHub main (artifacts/, registry)
                                                    │ ingestion (later)
                                                    ▼
                                   Neon PostgreSQL (compact app data)
                                                    │
                                                    ▼
                               Streamlit decision-support app / Power BI exports
```

## Package layout (`src/ldr/`)

| Module | Responsibility |
|---|---|
| `data` | Acquisition, manifest, schema checks, data-quality audit, temporal split, loaders |
| `cohort` | Population profiling, eligibility, stratified sampling, representativeness |
| `recovery` | Masking library and operation; seasonal-profile, Tobit and GBM recovery; conformal intervals |
| `forecasting` | Feature builder (leakage-safe), LightGBM quantile models, divergence |
| `inventory` | Newsvendor order logic |
| `simulation` | FEFO batch-level perishable simulator, Regimes A and B |
| `evaluation` | WAPE, WPE, MAE, ρ_DS, coverage, eligibility masks |
| `economics` | NTC, REV, ΔNTC, supporting KPIs |
| `experiments` | Registry, run orchestration, selection freeze, final evaluation |
| `utils` | Config loading and hashing, paths, resource/thermal guard, logging |

The application (`app/streamlit`) imports the **same** `ldr.simulation` and
`ldr.inventory` code as the research engine. The what-if simulator therefore uses the
validated logic and has no parallel implementation.

## Technology

Python ≥ 3.11 · Polars / DuckDB / PyArrow (data) · LightGBM (recovery GBM, forecasting) ·
statsmodels/SciPy (Tobit MLE) · pytest · Streamlit · SQLAlchemy + Alembic (PostgreSQL/Neon).
