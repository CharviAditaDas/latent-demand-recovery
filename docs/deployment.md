# Deployment (prepared, not yet connected)

Neon and Streamlit Community Cloud are **not connected**. No credentials are required
until the final integration stage (Phase 5).

## Neon (later)
1. The owner creates a Neon project and database manually.
2. Put the connection string in a local `.env` as `DATABASE_URL`, and never commit it.
3. Run the migrations (`db/migrations`, added in Phase 5).
4. Ingest the compact validated outputs from `artifacts/` (a script is added in Phase 5).

## Streamlit Community Cloud (later)
1. The owner connects the private GitHub repo in Streamlit Cloud.
2. The entry point is `app/streamlit/Home.py` (added in Phase 5).
3. Add `DATABASE_URL` under **App → Settings → Secrets**. It is never added to the repo.

## Power BI
Consumes compact validated CSV/Parquet exports produced by `scripts/export_results.py` (Phase 5).
