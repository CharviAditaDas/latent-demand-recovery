"""Consistency checks over committed artifacts (no raw dataset needed; skipped if artifacts are absent)."""

import json
import re

import numpy as np
import polars as pl
import pytest

from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT

APP = ARTIFACTS_DIR / "app"
needs_app = pytest.mark.skipif(not (APP / "whatif_inputs.parquet").exists(), reason="serving tables not generated")


def _schema_columns() -> dict:
    """Columns per table after every migration (CREATE TABLE plus additive ALTER TABLE ... ADD COLUMN)."""
    sql = "\n".join(p.read_text(encoding="utf-8") for p in sorted((REPO_ROOT / "db" / "migrations").glob("*.sql")))
    out = {}
    for m in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", sql, re.S):
        cols = []
        for line in m.group(2).splitlines():
            line = line.strip().rstrip(",")
            if not line or line.startswith(("PRIMARY KEY", "FOREIGN KEY", "--")):
                continue
            for part in line.split(","):
                tok = part.strip().split()
                if tok and tok[0] not in ("PRIMARY", "FOREIGN", "CHECK"):
                    cols.append(tok[0])
        out[m.group(1)] = set(cols)
    for m in re.finditer(r"ALTER TABLE (\w+) ADD COLUMN IF NOT EXISTS (\w+)", sql):
        out[m.group(1)].add(m.group(2))
    return out


@needs_app
def test_serving_tables_match_database_schema():
    from ldr.database.ingest import LOAD_ORDER

    schema = _schema_columns()
    for name in LOAD_ORDER:
        cols = set(pl.read_parquet(APP / f"{name}.parquet").columns)
        assert cols <= schema[name], f"{name}: {cols - schema[name]} not in schema"


@needs_app
@pytest.mark.parametrize("pipeline", ["raw", "recovered"])
def test_whatif_reproduces_research_simulation(pipeline):
    from ldr.app import whatif

    wi = pl.read_parquet(APP / "whatif_inputs.parquet").to_pandas()
    dec = pl.read_parquet(APP / "decision_recommendations.parquet").filter((pl.col("cost_ratio") == 1.0) & (pl.col("shelf_life") == 3)).to_pandas()
    sr = pl.read_parquet(APP / "simulation_results.parquet").filter(pl.col("scenario_id") == "B-external-NONE-R1.0-S3-L1").to_pandas()
    keys = dec[["store_id", "product_id"]].drop_duplicates().sample(25, random_state=0).itertuples(index=False)
    for s, p in keys:
        w = wi[(wi.store_id == s) & (wi.product_id == p)]
        r = whatif.run(w, pipeline, 1.0, 3)
        d = dec[(dec.store_id == s) & (dec.product_id == p)].iloc[0]
        e = sr[(sr.store_id == s) & (sr.product_id == p)].iloc[0]
        assert r["totals"]["recommended_order"] == pytest.approx(d[f"recommended_order_{pipeline}"], abs=1e-4)
        assert r["totals"]["ntc"] == pytest.approx(e[f"ntc_{pipeline}"], abs=1e-4)
        assert r["totals"]["lost"] == pytest.approx(e[f"lost_{pipeline}"], abs=1e-4)


@needs_app
def test_override_changes_only_the_decision_day():
    from ldr.app import whatif

    wi = pl.read_parquet(APP / "whatif_inputs.parquet").to_pandas()
    s, p = wi.iloc[0].store_id, wi.iloc[0].product_id
    w = wi[(wi.store_id == s) & (wi.product_id == p)]
    base = whatif.run(w, "recovered", 1.0, 3)["trajectory"]
    alt = whatif.run(w, "recovered", 1.0, 3, override=base.order_placed.iloc[6] + 5)["trajectory"]
    assert (alt.order_placed.iloc[:6].to_numpy() == base.order_placed.iloc[:6].to_numpy()).all()
    assert alt.order_placed.iloc[6] == pytest.approx(base.order_placed.iloc[6] + 5)
    assert (alt.sales <= alt.demand + 1e-12).all()


@pytest.mark.skipif(not (ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").exists(), reason="cohort not built")
def test_cohort_reproducible_from_seed():
    from ldr.cohort.selection import eligible_population, systematic_sample
    from ldr.utils.hashing import id_set_hash

    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    pop, _, _ = eligible_population(pl.read_parquet(ARTIFACTS_DIR / "reports" / "profiling" / "series_summary.parquet"))
    again = systematic_sample(pop, cm["n_series"], cm["config"]["seed"]).select("store_id", "product_id").sort("store_id", "product_id")
    committed = pl.read_csv(ARTIFACTS_DIR / "cohort" / "cohort_members.csv").select("store_id", "product_id").sort("store_id", "product_id")
    assert again.equals(committed)
    manifest = json.loads((ARTIFACTS_DIR / "manifests" / "dataset_manifest.json").read_text(encoding="utf-8"))
    h = id_set_hash(committed.rows(), extra={"config": cm["config"], "revision": manifest["revision"]})
    assert h == cm["cohort_hash"]


@pytest.mark.skipif(not (ARTIFACTS_DIR / "recovery" / "recovery_report.json").exists(), reason="recovery not run")
def test_conformal_calibrated_on_validation_only_and_selection_frozen_on_validation():
    r = json.loads((ARTIFACTS_DIR / "recovery" / "recovery_report.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))
    val_days = sum(rep["daily"]["n"] for rep in r["validation"][sel["selected_method"]]["replications"])
    assert r["internal_test"][sel["selected_method"]]["conformal"]["n_calibration"] == val_days
    best = min(sel["validation_daily_wape"], key=sel["validation_daily_wape"].get)
    assert best == sel["selected_method"]


@needs_app
def test_rev_sign_convention_and_no_currency_labels():
    sv = pl.read_parquet(APP / "scenario_value.parquet")
    runs = pl.read_parquet(APP / "simulation_runs.parquet")
    for sid in sv["scenario_id"].head(10):
        r = runs.filter(pl.col("scenario_id") == sid)
        raw = r.filter(pl.col("pipeline") == "raw")["ntc"][0]
        rec = r.filter(pl.col("pipeline") == "recovered")["ntc"][0]
        expected = (raw - rec) / max(abs(raw), 1e-6)
        assert sv.filter(pl.col("scenario_id") == sid)["rev"][0] == pytest.approx(expected, rel=1e-6)
    meta = dict(pl.read_parquet(APP / "app_metadata.parquet").iter_rows())
    assert "not AED/USD" in meta["economics_label"]
    assert np.isfinite(sv["rev"].to_numpy()).all()
