"""Validate the Neon serving database against the committed artifacts (no secrets in output)."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone

import polars as pl

from ldr.database.connection import connect, redact
from ldr.database.ingest import LOAD_ORDER, USER_TABLES
from ldr.utils.paths import ARTIFACTS_DIR

APP = ARTIFACTS_DIR / "app"
RAW_ROW_LIMIT = 1_000_000  # no serving table may approach raw-data scale (116M hourly rows)

NUMERIC_CHECKS = (  # (table, column): the database sum must equal the artifact sum
    ("recovery_results", "observed_sales"), ("recovery_results", "recovered_seasonal"), ("recovery_results", "recovered_gbm"),
    ("simulation_runs", "ntc"), ("simulation_runs", "fill_rate"), ("scenario_value", "rev"),
    ("simulation_results", "ntc_raw"), ("simulation_results", "ntc_recovered"),
    ("forecast_results", "raw_q50"), ("forecast_results", "recovered_q50"),
    ("decision_recommendations", "recommended_order_recovered"), ("whatif_inputs", "demand_eval"),
    ("store_skus", "dvs"), ("portfolio_indicators", "default_rev"),
    ("simulation_runs", "ntc_normalized"), ("scenario_value", "delta_ntc_pct"), ("quantile_eval", "pinball_loss"),
    ("forecast_quantile_extension", "recovered_q80"), ("simulation_daily", "orders"),
)


def _q(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchall()


def validate(app_url: str, admin_url: str | None = None) -> dict:
    out: dict = {"checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "target": redact(app_url).split("@")[1].split("/")[0]}
    checks: dict[str, bool] = {}
    with connect(app_url) as conn, conn.cursor() as cur:
        ver, user, db = _q(cur, "SELECT version(), current_user, current_database()")[0]
        out.update(server_version=ver.split(",")[0], role=user, database=db)
        checks["connect_as_app_role"] = user == "ldr_app"
        mig = [r[0] for r in _q(cur, "SELECT version FROM schema_migrations ORDER BY version")]
        out["migrations"] = mig
        checks["migrations_applied"] = mig[:3] == ["001_init", "002_app_role", "003_final_phase"]
        tables = {r[0] for r in _q(cur, "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")}
        required = set(LOAD_ORDER) | set(USER_TABLES) | {"schema_migrations"}
        out["missing_tables"] = sorted(required - tables)
        checks["required_tables_exist"] = not out["missing_tables"]
        cons = _q(cur, """SELECT c.contype, count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace
                         WHERE n.nspname = 'public' GROUP BY c.contype""")
        out["constraints"] = {k: v for k, v in cons}
        out["invalid_constraints"] = _q(cur, """SELECT conname FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace
                                              WHERE n.nspname = 'public' AND NOT c.convalidated""")
        checks["constraints_valid"] = not out["invalid_constraints"] and out["constraints"].get("p", 0) >= len(required) - 1 and out["constraints"].get("f", 0) >= 10
        out["indexes"] = int(_q(cur, "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public'")[0][0])
        checks["indexes_present"] = out["indexes"] >= len(required)
        counts, mismatches = {}, {}
        for t in LOAD_ORDER:
            n = int(_q(cur, f"SELECT count(*) FROM {t}")[0][0])
            exp = pl.read_parquet(APP / f"{t}.parquet").height
            counts[t] = n
            if n != exp:
                mismatches[t] = {"db": n, "artifact": exp}
        out["row_counts"], out["row_count_mismatches"] = counts, mismatches
        checks["row_counts_match_artifacts"] = not mismatches
        checks["no_raw_dataset_scale_tables"] = max(counts.values()) < RAW_ROW_LIMIT and not any("hour" in t for t in tables)
        cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
        db_coh = _q(cur, "SELECT cohort_id, cohort_hash, n_series FROM cohorts")
        checks["cohort_matches"] = db_coh == [(cm["cohort_id"], cm["cohort_hash"], cm["n_series"])]
        db_exp = {r[0] for r in _q(cur, "SELECT experiment_id FROM experiment_runs")}
        art_exp = set(pl.read_parquet(APP / "experiment_runs.parquet")["experiment_id"])
        checks["experiment_ids_match"] = db_exp == art_exp
        db_mv = {r[0] for r in _q(cur, "SELECT model_version_id FROM model_versions")}
        checks["model_versions_match"] = db_mv == set(pl.read_parquet(APP / "model_versions.parquet")["model_version_id"])
        db_sc = {r[0] for r in _q(cur, "SELECT scenario_id FROM scenarios")}
        checks["scenarios_match"] = db_sc == set(pl.read_parquet(APP / "scenarios.parquet")["scenario_id"])
        num = {}
        for t, c in NUMERIC_CHECKS:
            dbv = _q(cur, f"SELECT sum({c}::float8), count({c}) FROM {t}")[0]  # float8 accumulation (sum(real) is single precision)
            a = pl.read_parquet(APP / f"{t}.parquet")[c]
            av = float(a.fill_nan(None).sum()), int(a.fill_nan(None).drop_nulls().len())
            ok = dbv[1] == av[1] and math.isclose(dbv[0] or 0.0, av[0], rel_tol=1e-5, abs_tol=1e-3)
            num[f"{t}.{c}"] = {"db_sum": dbv[0], "artifact_sum": av[0], "db_non_null": dbv[1], "artifact_non_null": av[1], "ok": ok}
        out["numeric_parity"] = num
        checks["numeric_parity"] = all(v["ok"] for v in num.values())
        nulls = _q(cur, "SELECT count(*) FROM scenario_value WHERE rev IS NULL")[0][0] + \
            _q(cur, "SELECT count(*) FROM recovery_results WHERE recovered_seasonal IS NULL")[0][0]
        checks["no_unexpected_nulls"] = nulls == 0
        # NA semantics preserved: fill_rate NA where demand = 0 (never coerced to 0)
        bad_na = _q(cur, "SELECT count(*) FROM simulation_runs WHERE demand = 0 AND fill_rate IS NOT NULL")[0][0]
        checks["na_semantics_preserved"] = bad_na == 0
        # least privilege: the app role must not modify serving tables or create objects
        for name, stmt in (("deny_update_serving", "UPDATE scenarios SET shelf_life = shelf_life WHERE false"),
                           ("deny_create_table", "CREATE TABLE ldr_app_probe (x int)"),
                           ("deny_truncate", "TRUNCATE app_metadata")):
            try:
                cur.execute(stmt)
                checks[name] = False
            except Exception:
                checks[name] = True
            conn.rollback()
        # HITL write capability inside a transaction that is rolled back (no residue)
        cur.execute("""INSERT INTO manager_decisions (store_id, product_id, decision_day, cost_ratio, shelf_life, lead_time, pipeline,
                       recommended_order, override_order, reason) VALUES (0, 0, 89, 1, 3, 1, 'recovered', 1, 2, 'validation probe')
                       RETURNING decision_id""")
        did = cur.fetchone()[0]
        cur.execute("INSERT INTO decision_history (decision_id, action, new_override, actor) VALUES (%s, 'created', 2, 'validation')", (did,))
        checks["app_can_write_hitl_tables"] = True
        conn.rollback()
    out["checks"] = checks
    out["passed"] = all(checks.values())
    return out
