"""Load the compact serving tables (artifacts/app/*.parquet) into Neon via COPY.

Serving tables are research outputs and are replaced as a whole on re-ingestion. User data
(``users``, ``manager_decisions``, ``decision_history``) is never deleted.
"""

from __future__ import annotations

import math

import polars as pl

from ldr.database.connection import connect
from ldr.utils.paths import ARTIFACTS_DIR

APP = ARTIFACTS_DIR / "app"
LOAD_ORDER = (
    "stores", "skus", "store_skus", "cohorts", "cohort_members", "cohort_representativeness", "experiment_runs",
    "model_versions", "recovery_runs", "recovery_results", "forecast_runs", "forecast_results", "scenarios",
    "simulation_runs", "scenario_value", "segment_results", "simulation_results", "decision_recommendations",
    "whatif_inputs", "portfolio_indicators", "quantile_eval", "forecast_quantile_extension", "simulation_daily", "app_metadata",
)
USER_TABLES = ("users", "manager_decisions", "decision_history")


def _clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def load_table(conn, name: str, df: pl.DataFrame) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = %s ORDER BY ordinal_position", (name,))
        db_cols = [r[0] for r in cur.fetchall()]
        cols = [c for c in df.columns if c in db_cols]
        missing = [c for c in df.columns if c not in db_cols]
        if missing:
            raise ValueError(f"{name}: columns not in schema: {missing}")
        with cur.copy(f"COPY {name} ({', '.join(cols)}) FROM STDIN") as cp:
            for row in df.select(cols).iter_rows():
                cp.write_row([_clean(v) for v in row])
    return df.height


def ingest(url: str | None = None, replace: bool = False, log=print) -> dict:
    counts = {}
    with connect(url) as conn:
        if replace:
            with conn.cursor() as cur:
                cur.execute(f"TRUNCATE {', '.join(reversed(LOAD_ORDER))}")
            conn.commit()
        for name in LOAD_ORDER:
            df = pl.read_parquet(APP / f"{name}.parquet")
            counts[name] = load_table(conn, name, df)
            conn.commit()
            log(f"  {name}: {counts[name]:,} rows")
    return counts


def table_sizes(url: str | None = None) -> list[tuple[str, int, str]]:
    with connect(url) as conn, conn.cursor() as cur:
        cur.execute("""SELECT relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid))
                       FROM pg_stat_user_tables ORDER BY pg_total_relation_size(relid) DESC""")
        return cur.fetchall()
