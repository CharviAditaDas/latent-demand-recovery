"""Load the compact serving tables (artifacts/app/*.parquet) into Neon via COPY.

Two modes:
- ``ingest``: first load (or, with ``replace=True``, truncate and reload every serving table).
- ``upgrade``: bring an already loaded database to the committed artifacts in ONE transaction,
  changing only the rows that differ. Tables whose content already equals the artifact are not
  written at all, so the frozen Phase 1-3 results are left untouched. This is the mode for a
  production database.

User data (``users``, ``manager_decisions``, ``decision_history``) is never written by either mode.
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
# Serving tables derived only from the frozen Phase 1-3 artifacts (artifacts/manifests/frozen_phase1_3.json).
FROZEN_TABLES = (
    "stores", "skus", "store_skus", "cohorts", "cohort_members", "cohort_representativeness",
    "recovery_runs", "recovery_results", "forecast_runs", "forecast_results",
)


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


def _primary_key(cur, name: str) -> list[str]:
    cur.execute("""SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey)
                   WHERE i.indrelid = to_regclass(%s) AND i.indisprimary ORDER BY array_position(i.indkey::int[], a.attnum::int)""", (name,))
    pk = [r[0] for r in cur.fetchall()]
    if not pk:
        raise ValueError(f"{name}: no primary key; cannot upgrade row by row")
    return pk


def _user_fingerprint(cur) -> dict:
    """Row count and content hash of every user table (order-independent)."""
    out = {}
    for t in USER_TABLES:
        cur.execute(f"SELECT count(*), coalesce(sum(hashtextextended(t::text, 0)), 0) FROM {t} t")
        n, h = cur.fetchone()
        out[t] = (int(n), int(h))
    return out


def upgrade(url: str | None = None, log=print, dry_run: bool = False) -> dict:
    """Bring the serving tables to the committed artifacts, atomically and with the fewest writes.

    Every artifact is staged in a temporary table and compared with the live table by primary key.
    Only rows that are new, different or no longer present are inserted, updated or deleted. Everything
    happens in one transaction, which is rolled back unless every check holds:
    - the user tables are byte-for-byte unchanged;
    - no frozen Phase 1-3 table that already held data was written;
    - every serving table ends with exactly the artifact's row count.

    Returns ``{table: {"inserted", "updated", "deleted", "unchanged"}}``. With ``dry_run`` the same work is
    done and reported, then rolled back.
    """
    stats: dict = {}
    with connect(url) as conn, conn.cursor() as cur:
        users_before = _user_fingerprint(cur)
        meta = {}
        for name in LOAD_ORDER:
            df = pl.read_parquet(APP / f"{name}.parquet")
            cur.execute(f"CREATE TEMP TABLE stg_{name} (LIKE {name}) ON COMMIT DROP")
            load_table(conn, f"stg_{name}", df)
            cur.execute(f"ANALYZE stg_{name}")
            cur.execute(f"SELECT count(*) FROM {name}")
            before = int(cur.fetchone()[0])
            meta[name] = {"cols": df.columns, "pk": _primary_key(cur, name), "rows": df.height, "before": before}
            stats[name] = {"inserted": 0, "updated": 0, "deleted": 0, "unchanged": 0}
        for name in LOAD_ORDER:  # parents first: new rows, then changed rows
            m = meta[name]
            cols, on = ", ".join(m["cols"]), " AND ".join(f"t.{c} = s.{c}" for c in m["pk"])
            cur.execute(f"INSERT INTO {name} ({cols}) SELECT {cols} FROM stg_{name} s "
                        f"WHERE NOT EXISTS (SELECT 1 FROM {name} t WHERE {on})")
            stats[name]["inserted"] = cur.rowcount
            rest = [c for c in m["cols"] if c not in m["pk"]]
            if rest:
                cur.execute(f"UPDATE {name} t SET ({', '.join(rest)}) = ROW({', '.join('s.' + c for c in rest)}) FROM stg_{name} s "
                            f"WHERE {on} AND ({', '.join('t.' + c for c in rest)}) IS DISTINCT FROM ({', '.join('s.' + c for c in rest)})")
                stats[name]["updated"] = cur.rowcount  # a row inserted just above is never different, so it is not counted
        for name in reversed(LOAD_ORDER):  # children first: rows that are no longer in the artifacts
            on = " AND ".join(f"t.{c} = s.{c}" for c in meta[name]["pk"])
            cur.execute(f"DELETE FROM {name} t WHERE NOT EXISTS (SELECT 1 FROM stg_{name} s WHERE {on})")
            stats[name]["deleted"] = cur.rowcount
        problems = []
        for name in LOAD_ORDER:
            st, m = stats[name], meta[name]
            st["unchanged"] = m["rows"] - st["inserted"] - st["updated"]
            cur.execute(f"SELECT count(*) FROM {name}")
            after = int(cur.fetchone()[0])
            if after != m["rows"]:
                problems.append(f"{name}: {after} rows after upgrade, artifact has {m['rows']}")
            written = st["inserted"] + st["updated"] + st["deleted"]
            if name in FROZEN_TABLES and m["before"] and written:
                problems.append(f"{name}: frozen Phase 1-3 table would be modified ({st})")
            log(f"  {name:28s} +{st['inserted']:<7,} ~{st['updated']:<7,} -{st['deleted']:<7,} ={st['unchanged']:,}")
        if _user_fingerprint(cur) != users_before:
            problems.append("user tables changed")
        if problems or dry_run:
            conn.rollback()
            if problems:
                raise RuntimeError("upgrade rolled back, nothing was changed: " + "; ".join(problems))
            log("dry run: rolled back, nothing was changed")
        else:
            conn.commit()
    return stats


def table_sizes(url: str | None = None) -> list[tuple[str, int, str]]:
    with connect(url) as conn, conn.cursor() as cur:
        cur.execute("""SELECT relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid))
                       FROM pg_stat_user_tables ORDER BY pg_total_relation_size(relid) DESC""")
        return cur.fetchall()
