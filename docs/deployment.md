# DemandLens — Deployment: GitHub → Streamlit Community Cloud → Neon PostgreSQL (free tiers only)

```
Research engine (local/remote) → validated artifacts (artifacts/app/*.parquet, committed)
      → Neon PostgreSQL (compact serving tables) → Streamlit Community Cloud (decision support)
```

The app never runs research computation. If `DATABASE_URL` is not set, it reads the committed
serving tables, so it works even before Neon is connected.

## 0. Actual configuration (2026-10-01)

| Item | Value |
|---|---|
| Neon organization | "Bharat" (owner-designated; plan **free**) |
| Project | `latent-demand-recovery` (id `falling-sunset-49640331`); no other project was touched |
| Region / engine | AWS `us-east-2`, PostgreSQL 18.6 |
| Branch / database | `main` / `ldr` |
| Compute | autoscaling 0.25–0.5 CU (free tier), scale-to-zero default |
| Storage used | about 160 MB of 512 MB (branch limit) |
| Roles | `ldr_owner` (Neon-managed owner: migrations and ingestion only) · `ldr_app` (created by SQL, **not** in neon_superuser: SELECT on serving tables, INSERT/UPDATE only on `users`, `manager_decisions`, `decision_history`) |
| Migrations | `001_init`, `002_app_role` (tracked in `schema_migrations`) |
| Loaded | 955,548 rows in 21 serving tables (largest: `recovery_results` 485,000 daily rows); no hourly raw data |
| Validation | `scripts/validate_neon.py` → `artifacts/reports/neon_validation.json`: 18/18 checks pass |
| Live tests | `LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py`: 13/13 pass (all pages render from Neon; HITL override persists with history) |

Credentials exist only in the local git-ignored `.env` (`DATABASE_URL` = `ldr_app`,
`DATABASE_ADMIN_URL` = owner) and, for production, in Streamlit Secrets (`DATABASE_URL` only).

## 0a. Final-phase upgrade (2026-11-14): prepared, not yet applied to Neon

The final phase changes the serving data (sim-1.1) and adds migration `003_final_phase`. As of 2026-11-14 the Neon database still
holds the previous state (migrations `001`, `002`; sim-1.0 data; 3 saved manager decisions). It was inspected read-only and not
modified: the final-phase session could not open PostgreSQL connections, and replacing serving data needs the owner's go-ahead.

| Item | Value |
|---|---|
| Migration | `db/migrations/003_final_phase.sql`: **additive only** (new nullable columns on `simulation_runs` and `scenario_value`; new tables `quantile_eval`, `forecast_quantile_extension`, `simulation_daily`). Nothing is dropped or renamed; `users`, `manager_decisions` and `decision_history` are untouched |
| Serving data after the upgrade | 1,100,469 rows in 24 serving tables, about 185 MB (free-plan branch limit 512 MB). Phase 1–3 tables (`recovery_results`, `recovery_runs`, `forecast_results`, `forecast_runs`, cohort tables) reload with identical content |
| Rehearsal | On a local PostgreSQL 16 the exact production path was replayed: old schema and the 955,548 old rows plus a saved manager decision → `python scripts/ingest_neon.py --replace` → migration 003 applied, serving tables reloaded, the manager decision and its history preserved. `validate()` passed 18/18 checks and the live tests passed 16/16 (all 11 pages render from the database) |

**Order of operations when adopting the final phase** (the new app code needs the new tables, and the old app code does not accept the new daily inputs):

1. Merge the final-phase branch into `main`.
2. Immediately run, from a machine with `DATABASE_ADMIN_URL` in `.env`:
   ```bash
   python scripts/ingest_neon.py --replace   # applies 003, reloads serving tables; never touches user tables
   python scripts/validate_neon.py           # expect 18/18
   ```
3. Reboot the Streamlit app.

Until step 2 is done the deployed app (old code on `main`) keeps working against the old data. Without `DATABASE_URL` the app
always works from the committed serving tables, which are already the final-phase ones.

## 1. Neon (free plan)
1. Create **one** Neon project (free plan) with one database. Do not enable billing.
2. Copy the pooled connection string from *Dashboard → Connect*.
3. Local: put the owner string in `.env` (git-ignored) as `DATABASE_ADMIN_URL=…`, then run `python scripts/create_app_role.py`. It creates a random password for `ldr_app` and writes `DATABASE_URL` to `.env`.
4. Create the schema and load data:
   ```bash
   python scripts/ingest_neon.py            # applies db/migrations/*.sql, then COPY-loads artifacts/app/*.parquet
   python scripts/ingest_neon.py --replace  # reload serving tables (user tables are never truncated)
   ```

Expected size is about 150 MB, well below the 0.5 GB free-plan limit. The raw hourly dataset is never loaded.

## 2. Streamlit Community Cloud (free)
1. Go to https://share.streamlit.io, sign in with GitHub, and authorize access to the private repo `CharviAditaDas/latent-demand-recovery`.
2. **Create app**: repository `CharviAditaDas/latent-demand-recovery`, branch `main`, main file `app/streamlit/Home.py`. Under **Advanced settings**, choose Python **3.11**.
3. **Secrets** (App → Settings → Secrets). Copy the `DATABASE_URL` line (the `ldr_app` role) from your local `.env`. **Never** use the owner URL here:
   ```toml
   DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
   ```
4. Deploy. Dependencies come from the root `requirements.txt` (application runtime only).
5. Check the sidebar status, which reports the source the app actually reads from:
   - **Live data: Neon PostgreSQL**: `DATABASE_URL` is set and a live query succeeded (re-checked at most once a minute).
   - **Neon PostgreSQL unreachable**: `DATABASE_URL` is set but the database did not answer. Pages that need data show an error; they never silently fall back.
   - **Offline fallback: committed serving tables**: no `DATABASE_URL` was found. This is intended for local development and CI only. If production shows it, add the secret in step 3 and reboot the app (App → ⋮ → Reboot).

   The application runtime never reads `DATABASE_ADMIN_URL`; a test enforces this.

## 3. Security
- `.env`, `.streamlit/secrets.toml` and every credential pattern are git-ignored. Only `.env.example` and `.streamlit/secrets.toml.example` (placeholders) are committed.
- The app writes only to `manager_decisions` and `decision_history` (the human-in-the-loop log).
- CI (GitHub Actions) runs lint and unit tests only. It needs no secrets and runs no heavy jobs.

## 4. Local run
```bash
pip install -r requirements-dev.txt && pip install -e .
streamlit run app/streamlit/Home.py
```
