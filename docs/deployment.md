# Deployment: GitHub → Streamlit Community Cloud → Neon PostgreSQL (free tiers only)

```
Research engine (local/remote) → validated artifacts (artifacts/app/*.parquet, committed)
      → Neon PostgreSQL (compact serving tables) → Streamlit Community Cloud (decision support)
```

The app never runs research computation. If `DATABASE_URL` is not set, it reads the committed
serving tables, so it works even before Neon is connected.

## 1. Neon (free plan)
1. Create **one** Neon project (free plan) with one database. Do not enable billing.
2. Copy the pooled connection string from *Dashboard → Connect*.
3. Local: put it in `.env` (git-ignored) as `DATABASE_URL=postgresql://…?sslmode=require`.
4. Create the schema and load data:
   ```bash
   python scripts/ingest_neon.py            # applies db/migrations/*.sql, then COPY-loads artifacts/app/*.parquet
   python scripts/ingest_neon.py --replace  # reload serving tables (user tables are never truncated)
   ```

Expected size is about 150 MB, well below the 0.5 GB free-plan limit. The raw hourly dataset is never loaded.

## 2. Streamlit Community Cloud (free)
1. Go to https://share.streamlit.io, sign in with GitHub, and authorize access to the private repo `CharviAditaDas/latent-demand-recovery`.
2. **Create app**: repository `CharviAditaDas/latent-demand-recovery`, branch `main`, main file `app/streamlit/Home.py`. Under **Advanced settings**, choose Python **3.11**.
3. **Secrets** (App → Settings → Secrets):
   ```toml
   DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
   ```
4. Deploy. Dependencies come from the root `requirements.txt` (application runtime only).

## 3. Security
- `.env`, `.streamlit/secrets.toml` and every credential pattern are git-ignored. Only `.env.example` and `.streamlit/secrets.toml.example` (placeholders) are committed.
- The app writes only to `manager_decisions` and `decision_history` (the human-in-the-loop log).
- CI (GitHub Actions) runs lint and unit tests only. It needs no secrets and runs no heavy jobs.

## 4. Local run
```bash
pip install -r requirements-dev.txt && pip install -e .
streamlit run app/streamlit/Home.py
```
