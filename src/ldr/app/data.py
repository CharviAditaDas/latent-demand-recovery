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
    "segment_results", "portfolio_indicators", "app_metadata", "quantile_eval", "simulation_daily",
)


class Repository:
    # Serving tables are static between ingestions, so small tables are cached per process.
    # HITL tables (manager_decisions) are never cached.
    _table_cache: dict = {}

    def __init__(self, url: str | None = None):
        self.url = url if url is not None else database_url()
        self.backend = "neon" if self.url else "artifacts"

    # ---------------------------------------------------------------- generic
    _conn: dict = {}

    def _connection(self, fresh: bool = False):
        """One read connection per process (reused across reruns); reopened if Neon closed it."""
        from ldr.database.connection import connect

        c = Repository._conn.get(self.url)
        if fresh or c is None or c.closed:
            c = connect(self.url, autocommit=True)
            Repository._conn[self.url] = c
        return c

    def _sql(self, query: str, params: tuple = ()) -> pd.DataFrame:
        for attempt in (0, 1):
            try:
                with self._connection(fresh=attempt == 1).cursor() as cur:
                    cur.execute(query, params)
                    cols = [d.name for d in cur.description]
                    return pd.DataFrame(cur.fetchall(), columns=cols)
            except Exception:
                if attempt:
                    raise
        raise RuntimeError("unreachable")

    _ping: dict = {}

    def status(self) -> str:
        """Actual runtime source: "neon" (live query succeeded), "neon_unreachable" or "artifacts".

        The result of the live check is reused for 60 s so the sidebar costs at most one round-trip a minute.
        """
        if self.backend != "neon":
            return "artifacts"
        import time

        ok, at = Repository._ping.get(self.url, (False, 0.0))
        if time.monotonic() - at > 60:
            try:
                ok = bool(self._sql("SELECT 1 AS ok")["ok"].iloc[0] == 1)
            except Exception:
                ok = False
            Repository._ping[self.url] = (ok, time.monotonic())
        return "neon" if ok else "neon_unreachable"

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

    def decision_quantile_series(self, store_id: int, product_id: int) -> pd.DataFrame:
        """Decision quantiles (Q20, Q33.3, Q50, Q66.7, Q80) for the seven horizons at the display origins."""
        return self._series_rows("forecast_quantile_extension", store_id, product_id).sort_values(["origin_day", "horizon"])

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

    def _cached(self, key: str, fn) -> pd.DataFrame:
        """Static aggregates over serving tables, cached per process (research outputs do not change)."""
        k = (self.url or "artifacts", key)
        if k not in Repository._table_cache:
            Repository._table_cache[k] = fn()
        return Repository._table_cache[k].copy()

    def forecast_divergence_summary(self) -> pd.DataFrame:
        def neon():
            return self._sql("""SELECT origin_day, horizon, avg(material_divergence::int)::float8 AS share_material,
                                avg(abs_divergence)::float8 AS mean_abs, avg(recovered_q50 - raw_q50)::float8 AS mean_signed,
                                avg(raw_q50)::float8 AS mean_raw_q50, avg(recovered_q50)::float8 AS mean_recovered_q50
                                FROM forecast_results GROUP BY origin_day, horizon ORDER BY origin_day, horizon""")

        def local():
            df = _parquet("forecast_results")
            g = df.assign(sgn=df.recovered_q50 - df.raw_q50).groupby(["origin_day", "horizon"])
            return pd.DataFrame({"share_material": g.material_divergence.mean(), "mean_abs": g.abs_divergence.mean(),
                                 "mean_signed": g.sgn.mean(), "mean_raw_q50": g.raw_q50.mean(),
                                 "mean_recovered_q50": g.recovered_q50.mean()}).reset_index()

        return self._cached("forecast_divergence_summary", neon if self.backend == "neon" else local)

    def daily_totals(self) -> pd.DataFrame:
        """Portfolio-level observed vs recovered demand by day (compact aggregate)."""
        def neon():
            return self._sql("""SELECT day, date, sum(observed_sales)::float8 AS observed, sum(recovered_seasonal)::float8 AS recovered,
                                avg(censored::int)::float8 AS censored_share FROM recovery_results GROUP BY day, date ORDER BY day""")

        def local():
            df = _parquet("recovery_results")
            g = df.groupby(["day", "date"])
            return pd.DataFrame({"observed": g.observed_sales.sum(), "recovered": g.recovered_seasonal.sum(),
                                 "censored_share": g.censored.mean()}).reset_index()

        return self._cached("daily_totals", neon if self.backend == "neon" else local)

    def decision_summary(self) -> pd.DataFrame:
        """Portfolio decision aggregates at the day-89 decision, per cost ratio x shelf life (L = 1)."""
        cols = ["recommended_order_raw", "recommended_order_recovered", "forecast_q50_raw", "forecast_q50_recovered",
                "on_hand_raw", "on_hand_recovered"]

        def neon():
            sums = ", ".join(f"sum({c})::float8 AS {c}" for c in cols)
            return self._sql(f"""SELECT cost_ratio, shelf_life, {sums}, avg(material_order_change::int)::float8 AS share_material_order_change,
                                 count(*) AS n FROM decision_recommendations GROUP BY cost_ratio, shelf_life ORDER BY cost_ratio, shelf_life""")

        def local():
            df = _parquet("decision_recommendations")
            g = df.groupby(["cost_ratio", "shelf_life"])
            out = g[cols].sum()
            out["share_material_order_change"] = g.material_order_change.mean()
            out["n"] = g.size()
            return out.reset_index()

        return self._cached("decision_summary", neon if self.backend == "neon" else local)

    # ---------------------------------------------------------------- HITL writes
    def validate_manager_decision(self, row: dict) -> list[str]:
        """Problems that would make a decision record malformed; empty if it can be saved."""
        return validate_manager_decision(row, self.table("store_skus"))

    def save_manager_decision(self, row: dict) -> int | None:
        """Insert one decision and its 'created' history event in a single transaction (append-only log).

        Raises ``InvalidDecision`` (nothing is written) if the record fails validation. Returns None on the offline backend.
        """
        problems = self.validate_manager_decision(row)
        if problems:
            raise InvalidDecision(problems)
        if self.backend != "neon":
            return None
        from ldr.database.connection import connect

        row = {k: (lambda v: v.item() if hasattr(v, "item") else v)(row.get(k)) for k in DECISION_FIELDS}  # numpy scalars -> Python
        cols = ", ".join(row)
        ph = ", ".join(["%s"] * len(row))
        with connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(f"INSERT INTO manager_decisions ({cols}) VALUES ({ph}) RETURNING decision_id", tuple(row.values()))
            did = cur.fetchone()[0]
            cur.execute("INSERT INTO decision_history (decision_id, action, new_override, actor) VALUES (%s, 'created', %s, %s)",
                        (did, row["override_order"], "manager"))
            conn.commit()
        return did

    def manager_decisions(self, store_id: int | None = None, product_id: int | None = None) -> pd.DataFrame:
        """Saved decisions, newest first; optionally for one store-SKU. Never cached."""
        if self.backend != "neon":
            return pd.DataFrame()
        if store_id is not None and product_id is not None:
            return self._sql("SELECT * FROM manager_decisions WHERE store_id = %s AND product_id = %s ORDER BY created_at DESC, decision_id DESC",
                             (int(store_id), int(product_id)))
        return self._sql("SELECT * FROM manager_decisions ORDER BY created_at DESC, decision_id DESC LIMIT 500")

    def decision_history(self) -> pd.DataFrame:
        """Decision events (created / updated / withdrawn) with the store-SKU they belong to, newest first. Never cached."""
        if self.backend != "neon":
            return pd.DataFrame()
        return self._sql("""SELECT h.history_id, h.decision_id, h.action, h.old_override, h.new_override, h.actor, h.at,
                                   d.store_id, d.product_id
                            FROM decision_history h JOIN manager_decisions d USING (decision_id)
                            ORDER BY h.at DESC, h.history_id DESC LIMIT 500""")


DECISION_FIELDS = ("store_id", "product_id", "decision_day", "cost_ratio", "shelf_life", "lead_time", "pipeline", "recommended_order",
                   "override_order", "reason", "simulated_lost", "simulated_spoilage", "simulated_fill_rate", "simulated_ntc", "recommended_ntc")
REQUIRED_FIELDS = ("store_id", "product_id", "decision_day", "cost_ratio", "shelf_life", "lead_time", "pipeline", "recommended_order",
                   "override_order")
ALLOWED_COST_RATIOS = (0.25, 0.5, 1.0, 2.0, 4.0)
ALLOWED_SHELF_LIVES = (1, 3, 5, 7)
REASON_MAX_CHARS = 500


class InvalidDecision(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def _finite(x) -> bool:
    import math

    try:
        return x is not None and not isinstance(x, bool) and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def validate_manager_decision(row: dict, store_skus: pd.DataFrame | None = None) -> list[str]:
    """Checks the record against the schema and the app's operating grid. Mirrors the database constraints so a bad
    record is refused with a readable message before anything is sent."""
    p = []
    missing = [k for k in REQUIRED_FIELDS if row.get(k) is None or (isinstance(row.get(k), str) and not row[k].strip())]
    if missing:
        p.append("Missing required field(s): " + ", ".join(missing) + ".")
    unknown = sorted(set(row) - set(DECISION_FIELDS))
    if unknown:
        p.append("Unexpected field(s): " + ", ".join(unknown) + ".")
    if row.get("pipeline") is not None and row["pipeline"] not in ("raw", "recovered"):
        p.append("Demand signal must be 'raw' or 'recovered'.")
    if row.get("cost_ratio") is not None and (not _finite(row["cost_ratio"]) or float(row["cost_ratio"]) not in ALLOWED_COST_RATIOS):
        p.append("Cost ratio Cu/Co must be one of 0.25, 0.5, 1, 2, 4.")
    if row.get("shelf_life") is not None and (not _finite(row["shelf_life"]) or float(row["shelf_life"]) not in ALLOWED_SHELF_LIVES):
        p.append("Shelf life must be 1, 3, 5 or 7 days.")
    if row.get("lead_time") is not None and (not _finite(row["lead_time"]) or float(row["lead_time"]) != 1):
        p.append("Lead time must be 1 day.")
    if row.get("decision_day") is not None and (not _finite(row["decision_day"]) or float(row["decision_day"]) != 89):
        p.append("Decision day must be 89.")
    for k, label in (("override_order", "Decided order quantity"), ("recommended_order", "Recommended order quantity")):
        v = row.get(k)
        if v is not None and (not _finite(v) or float(v) < 0):
            p.append(f"{label} must be a finite number of at least 0.")
    for k in ("simulated_lost", "simulated_spoilage", "simulated_fill_rate", "simulated_ntc", "recommended_ntc"):
        if row.get(k) is not None and not _finite(row[k]):
            p.append(f"{k} must be a finite number.")
    reason = row.get("reason")
    if reason is not None and (not isinstance(reason, str) or len(reason) > REASON_MAX_CHARS):
        p.append(f"Reason must be text of at most {REASON_MAX_CHARS} characters.")
    s, q = row.get("store_id"), row.get("product_id")
    if store_skus is not None and s is not None and q is not None:
        try:
            ok = bool(((store_skus.store_id == int(s)) & (store_skus.product_id == int(q))).any())
        except (TypeError, ValueError):
            ok = False
        if not ok:
            p.append(f"Store {s} / SKU {q} is not in the frozen cohort.")
    return p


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
        "quantile_extension": j(ARTIFACTS_DIR / "forecast" / "quantile_extension_report.json"),
        "simulation": j(ARTIFACTS_DIR / "simulation" / "simulation_report.json"),
        "manifest": j(ARTIFACTS_DIR / "manifests" / "dataset_manifest.json"),
    }
