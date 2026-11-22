# DemandLens — Deployment: GitHub → Streamlit Community Cloud → Neon PostgreSQL (free tiers only)

```
Research engine (local/remote) → validated artifacts (artifacts/app/*.parquet, committed)
      → Neon PostgreSQL (compact serving tables) → Streamlit Community Cloud (decision support)
```

The app never runs research computation. If `DATABASE_URL` is not set, it reads the committed
serving tables, so it works even before Neon is connected.

## 0. Actual configuration (set up 2026-10-01; status as of 2026-11-22, project closure)

| Item | Value |
|---|---|
| Neon organization | "Bharat" (owner-designated; plan **free**) |
| Project | `latent-demand-recovery` (id `falling-sunset-49640331`); no other project was touched |
| Region / engine | AWS `us-east-2`, PostgreSQL 18.6 |
| Branch / database | `main` / `ldr` |
| Compute | autoscaling 0.25–0.5 CU (free tier), scale-to-zero default |
| Storage used | about 244 MB of 512 MB (branch limit) |
| Roles | `ldr_owner` (Neon-managed owner: migrations and ingestion only) · `ldr_app` (created by SQL, **not** in neon_superuser: SELECT on serving tables, INSERT/UPDATE only on `users`, `manager_decisions`, `decision_history`) |
| Migrations | `001_init`, `002_app_role`, `003_final_phase` (tracked in `schema_migrations`) |
| Loaded | 1,100,469 rows in 24 serving tables, sim-1.1 / forecast-1.1 (largest: `recovery_results` 485,000 daily rows); no hourly raw data |
| HITL tables | The three test decisions (ids 16, 17, 18) and their history rows were removed on 2026-11-15 with owner approval. On 2026-11-22 the final UAT wrote two temporary records: a production persistence probe (`decision_id` 22, reason starting `[UAT-TEST 2026-11-22]`) and decision 23, saved through the live UI. Both, with their history events, were removed the same day in the controlled owner-side cleanup. **Both tables hold 0 rows**; no UAT record remains (see `docs/uat_closure_2026-11-22.md`) |
| Validation | `scripts/validate_neon.py` → `artifacts/reports/neon_validation.json`. The committed report (2026-10-04, 18/18 pass) predates the final-phase load; the sim-1.1 production data was validated at the final acceptance on 2026-11-15. Re-run the script from a machine with a PostgreSQL connection to refresh the committed report |
| Live tests | `LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py`: 16 tests (all pages render from Neon; HITL override persists with history). The HITL test inserts and then deletes one production row |
| Streamlit | Deployed on Streamlit Community Cloud from `main`; live Neon connection verified; all 11 pages passed the final acceptance test (2026-11-15, `c542daa`). Final UAT closed on 2026-11-22 on build `7781d97` (v0.2.0): 11/11 live sections, live manager-decision save and persistence, CSV, responsive, navigation and security checks passed |
| Integrity (2026-11-22, after UAT cleanup) | 28 tables; migrations 001–003; 28 PK, 20 FK, 22 CHECK, 1 unique, 141 NOT NULL constraints and 36 indexes valid; research, serving and metadata tables unchanged; app-role permissions unchanged |

Credentials exist only in the local git-ignored `.env` (`DATABASE_URL` = `ldr_app`,
`DATABASE_ADMIN_URL` = owner) and, for production, in Streamlit Secrets (`DATABASE_URL` only).

## 0a. Final-phase upgrade (2026-11-14): schema applied; serving data since loaded and validated

The final phase changes the serving data (sim-1.1) and adds migration `003_final_phase`.

| Step | State on 2026-11-14 |
|---|---|
| Target verified | Organization "Bharat" (`org-withered-cherry-82984086`), project `latent-demand-recovery` (`falling-sunset-49640331`), branch `main`, database `ldr`, owner role `ldr_owner`. Before any change: migrations `001`, `002`; 955,548 serving rows whose checksums equal the committed pre-final-phase artifacts; 3 manager decisions (ids 16, 17, 18) with 3 history rows |
| Migration `003_final_phase` | **Applied** in one transaction through the Neon integration. Additive only (new nullable columns on `simulation_runs` and `scenario_value`; new tables `quantile_eval`, `forecast_quantile_extension`, `simulation_daily`, readable by `ldr_app`). Afterwards the production schema is column-for-column identical to the rehearsal schema, the existing data checksums are unchanged and the 3 manager decisions are intact. The previously deployed app code was tested against this intermediate state (15/15 live-style tests on a replica) |
| Serving data (sim-1.1, forecast-1.1 tables) | Not loaded on 2026-11-14: it needs a PostgreSQL connection from a machine that holds `DATABASE_ADMIN_URL`, and the cloud session that applied the migration could not open one (port 5432 is not reachable from it, and bulk data cannot go through the SQL-statement integration). **Since loaded and validated:** production holds 1,100,469 rows in 24 serving tables, the total the rehearsal below predicted, and `app_metadata` reports `sim-1.1` / `forecast-1.1` (verified 2026-11-15) |

**Loading the serving data (production path).** `--upgrade` stages every artifact, compares it with the live table by primary key and
writes only rows that are new, different or gone, all in **one transaction**. It rolls back unless the user tables are byte-for-byte
unchanged, no frozen Phase 1–3 table was written and every table ends with the artifact's row count.

```bash
python scripts/ingest_neon.py --upgrade --dry-run   # report only, rolled back
python scripts/ingest_neon.py --upgrade             # commit
python scripts/validate_neon.py                     # expect 18/18
LDR_NEON_TESTS=1 pytest tests/integration/test_neon.py   # expect 16 passed
```

Rehearsal on a local PostgreSQL 16 seeded with the exact production state (same checksums, the 3 manager decisions with their ids):
144,921 rows inserted, 283,166 updated, 0 deleted, 672,382 left untouched, in about 17 s. All ten Phase 1–3 tables (`stores`, `skus`,
`store_skus`, cohort tables, `recovery_runs`, `recovery_results`, `forecast_runs`, `forecast_results`) had zero writes. A second run was a
no-op. `validate()` passed 18/18 and the live tests 16/16; the manager decisions and their history were unchanged. Result: 1,100,469 rows
in 24 serving tables.

`--replace` (truncate and reload everything) still exists for rebuilding a scratch database. Do not use it on production: it is not
atomic and it rewrites the Phase 1–3 tables.

**Order of operations** (the new app code needs the new data, and the old app code does not accept the new daily inputs):
load the serving data, validate, then merge the final-phase code into `main` and reboot the Streamlit app.

## 1. Neon (free plan)
1. Create **one** Neon project (free plan) with one database. Do not enable billing.
2. Copy the pooled connection string from *Dashboard → Connect*.
3. Local: put the owner string in `.env` (git-ignored) as `DATABASE_ADMIN_URL=…`, then run `python scripts/create_app_role.py`. It creates a random password for `ldr_app` and writes `DATABASE_URL` to `.env`.
4. Create the schema and load data:
   ```bash
   python scripts/ingest_neon.py            # applies db/migrations/*.sql, then COPY-loads artifacts/app/*.parquet
   python scripts/ingest_neon.py --upgrade  # later releases: atomic, writes only rows that differ (see §0a)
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
6. Check the build line at the bottom of the sidebar status box, for example
   `Build: DemandLens v0.2.0 · main@1a2b3c4 · started 2026-11-22 14:05 UTC` (full commit on hover, and on page 10 under
   *Running application build*). It is the commit of the checkout the app runs from, read with `git` or from `.git` directly,
   so a tester can match the live app to a commit on `main`. "started" is when the app process last (re)started. On a host
   without a Git checkout, set the optional, non-secret environment variable `LDR_BUILD_COMMIT` to the deployed SHA.
   Nothing in the build line comes from credentials.

## 3. Security
- `.env`, `.streamlit/secrets.toml` and every credential pattern are git-ignored. Only `.env.example` and `.streamlit/secrets.toml.example` (placeholders) are committed.
- The app writes only to `manager_decisions` and `decision_history` (the human-in-the-loop log). Each save is one transaction that
  inserts a decision and its `created` history event; the log is append-only (a repeat save adds a new decision, nothing is
  updated or deleted, and `ldr_app` has no DELETE privilege). Records are validated before anything is sent (required fields,
  order quantity finite and ≥ 0, Cu/Co and shelf life on the scenario grid, store-SKU in the cohort, reason ≤ 500 characters);
  database errors are never shown to the user, because driver messages can contain connection details.
- CI (GitHub Actions) runs lint and unit tests only. It needs no secrets and runs no heavy jobs.

## 4. Local run
```bash
pip install -r requirements-dev.txt && pip install -e .
streamlit run app/streamlit/Home.py
```
