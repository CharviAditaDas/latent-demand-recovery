"""Read-only data access for the app. Backend: Neon (DATABASE_URL) or committed serving tables.

Both backends expose the same tables with the same columns (artifacts/app/*.parquet mirror the DB).
Writes are limited to manager decisions (HITL), which go to Neon if connected; otherwise they
are kept in the session only.
"""

from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from ldr.database.connection import database_url
from ldr.utils.paths import ARTIFACTS_DIR

APP = ARTIFACTS_DIR / "app"
SMALL_TABLES = (
    "stores", "skus", "store_skus", "cohorts", "cohort_members", "cohort_representativeness", "experiment_runs",
    "model_versions", "recovery_runs", "forecast_runs", "scenarios", "simulation_runs", "scenario_value",
    "segment_results", "portfolio_indicators", "app_metadata",
)


class Repository:
    # Serving tables are static between ingestions, so small tables are cached per process.
    # HITL tables (manager_decisions) are never cached.
    _table_cache: dict = {}

    def __init__(self, url: str | None = None):
        self.url = url if url is not None else database_url()
        self.backend = "neon" if self.url else "artifacts"

    # ---------------------------------------------------------------- generic
    def _sql(self, query: str, params: tuple = ()) -> pd.DataFrame:
        from ldr.database.connection import connect

        with connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(query, params)
            cols = [d.name for d in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)

    def table(self, name: str) -> pd.DataFrame:
        if name not in SMALL_TABLES:
            raise ValueError(f"{name} is a large table; use a filtered accessor")
        if self.backend == "neon":
            key = (self.url, name)
            if key not in Repository._table_cache:
                Repository._table_cache[key] = self._sql(f"SELECT * FROM {name}")
            return Repository._table_cache[key].copy()
        return pd.read_parquet(APP / f"{name}.parquet")

    def _series_rows(self, name: str, store_id: int, product_id: int, extra: str = "") -> pd.DataFrame:
        if self.backend == "neon":
            return self._sql(f"SELECT * FROM {name} WHERE store_id = %s AND product_id = %s {extra}", (store_id, product_id))
        df = _parquet(name)
        return df[(df.store_id == store_id) & (df.product_id == product_id)].copy()

    # ---------------------------------------------------------------- accessors
    def metadata(self) -> dict:
        m = self.table("app_metadata")
        return dict(zip(m["key"], m["value"]))

    def recovery_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        return self._series_rows("recovery_results", store_id, product_id).sort_values("day")

    def forecast_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        return self._series_rows("forecast_results", store_id, product_id).sort_values(["origin_day", "horizon"])

    def decisions_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        return self._series_rows("decision_recommendations", store_id, product_id)

    def whatif_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        return self._series_rows("whatif_inputs", store_id, product_id).sort_values("day")

    def simulation_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        return self._series_rows("simulation_results", store_id, product_id)

    def material_divergences(self, origin_day: int = 89, limit: int = 200) -> pd.DataFrame:
        if self.backend == "neon":
            return self._sql("""SELECT * FROM forecast_results WHERE origin_day = %s AND material_divergence
                                ORDER BY abs_divergence DESC LIMIT %s""", (origin_day, limit))
        df = _parquet("forecast_results")
        df = df[(df.origin_day == origin_day) & df.material_divergence]
        return df.sort_values("abs_divergence", ascending=False).head(limit)

    def forecast_divergence_summary(self) -> pd.DataFrame:
        if self.backend == "neon":
            return self._sql("""SELECT origin_day, horizon, avg(material_divergence::int) AS share_material,
                                avg(abs_divergence) AS mean_abs, avg(recovered_q50 - raw_q50) AS mean_signed
                                FROM forecast_results GROUP BY origin_day, horizon ORDER BY origin_day, horizon""")
        df = _parquet("forecast_results")
        g = df.assign(sgn=df.recovered_q50 - df.raw_q50).groupby(["origin_day", "horizon"])
        return pd.DataFrame({"share_material": g.material_divergence.mean(), "mean_abs": g.abs_divergence.mean(),
                             "mean_signed": g.sgn.mean()}).reset_index()

    def daily_totals(self) -> pd.DataFrame:
        """Portfolio-level observed vs recovered demand by day (compact aggregate)."""
        if self.backend == "neon":
            return self._sql("""SELECT day, date, sum(observed_sales) AS observed, sum(recovered_seasonal) AS recovered,
                                avg(censored::int) AS censored_share FROM recovery_results GROUP BY day, date ORDER BY day""")
        df = _parquet("recovery_results")
        g = df.groupby(["day", "date"])
        return pd.DataFrame({"observed": g.observed_sales.sum(), "recovered": g.recovered_seasonal.sum(),
                             "censored_share": g.censored.mean()}).reset_index()

    # ---------------------------------------------------------------- HITL writes
    def save_manager_decision(self, row: dict) -> int | None:
        if self.backend != "neon":
            return None
        from ldr.database.connection import connect

        cols = ", ".join(row)
        ph = ", ".join(["%s"] * len(row))
        with connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO manager_decisions ({cols}) VALUES ({ph}) RETURNING decision_id", tuple(row.values()))
            did = cur.fetchone()[0]
            cur.execute("INSERT INTO decision_history (decision_id, action, new_override, actor) VALUES (%s, 'created', %s, %s)",
                        (did, row["override_order"], "manager"))
            conn.commit()
        return did

    def manager_decisions(self) -> pd.DataFrame:
        if self.backend != "neon":
            return pd.DataFrame()
        return self._sql("SELECT * FROM manager_decisions ORDER BY created_at DESC LIMIT 500")


@lru_cache(maxsize=16)
def _parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(APP / f"{name}.parquet")


@lru_cache(maxsize=1)
def research_reports() -> dict:
    """Compact JSON reports committed with the research artifacts (always available read-only)."""
    def j(p):
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    return {
        "profile": j(ARTIFACTS_DIR / "reports" / "profiling" / "profile.json"),
        "cohort": j(ARTIFACTS_DIR / "cohort" / "cohort_manifest.json"),
        "size_selection": j(ARTIFACTS_DIR / "cohort" / "size_selection.json"),
        "representativeness": j(ARTIFACTS_DIR / "cohort" / "representativeness.json"),
        "recovery": j(ARTIFACTS_DIR / "recovery" / "recovery_report.json"),
        "selection": j(ARTIFACTS_DIR / "recovery" / "selection.json"),
        "forecast": j(ARTIFACTS_DIR / "forecast" / "forecast_report.json"),
        "simulation": j(ARTIFACTS_DIR / "simulation" / "simulation_report.json"),
        "manifest": j(ARTIFACTS_DIR / "manifests" / "dataset_manifest.json"),
    }
