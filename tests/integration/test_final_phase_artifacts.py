"""Integrity checks over the committed final-phase artifacts (no raw dataset needed; skipped if absent).

They cover the acceptance criteria that can be verified from results alone: frozen Phase 1–3
artifacts are untouched, every decision quantile exists for both pipelines and all horizons, the
40-cell grid is complete per demand regime, the metrics are internally consistent, and every daily
order can be replayed from the committed inputs.
"""

import hashlib
import importlib.util
import json

import numpy as np
import polars as pl
import pytest

from ldr.economics import value as V
from ldr.inventory.policy import COST_RATIOS, critical_ratio, quantile_name
from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT

FC = ARTIFACTS_DIR / "forecast"
SIM = ARTIFACTS_DIR / "simulation"
needs_ext = pytest.mark.skipif(not (FC / "quantile_extension_report.json").exists(), reason="quantile extension not run")
needs_sim = pytest.mark.skipif(not (SIM / "business_value_grid.csv").exists(), reason="final-phase simulation not run")
LABELS = ("q20", "q33", "q50", "q67", "q80")
SHELF_LIVES = (1, 3, 5, 7)


def _grid(lead_time: int = 1) -> pl.DataFrame:
    return pl.read_csv(SIM / "business_value_grid.csv", infer_schema_length=None).filter(pl.col("lead_time") == lead_time)


# ------------------------------------------------------------------ frozen Phase 1-3
def test_frozen_phase_1_to_3_artifacts_are_unchanged():
    manifest = json.loads((ARTIFACTS_DIR / "manifests" / "frozen_phase1_3.json").read_text(encoding="utf-8"))
    assert len(manifest["files"]) >= 20
    changed = [rel for rel, sha in manifest["files"].items()
               if hashlib.sha256((REPO_ROOT / rel).read_bytes()).hexdigest() != sha]
    assert not changed, f"frozen Phase 1-3 artifacts were modified: {changed}"


# ------------------------------------------------------------------ quantile extension
@needs_ext
def test_extension_covers_every_quantile_pipeline_and_horizon():
    r = json.loads((FC / "quantile_extension_report.json").read_text(encoding="utf-8"))
    assert r["quantiles"] == {"Q20": 0.2, "Q33.3": pytest.approx(1 / 3, abs=1e-15), "Q50": 0.5, "Q66.7": pytest.approx(2 / 3, abs=1e-15), "Q80": 0.8}
    assert r["new_quantiles"] == ["Q20", "Q33.3", "Q66.7", "Q80"] and r["horizons"] == [1, 2, 3, 4, 5, 6, 7] and r["n_series"] == 5000
    for p in ("raw", "recovered"):
        assert set(r["model_hashes"][p]["final"]) == {f"{lab}_h{h}" for lab in ("q20", "q33", "q67", "q80") for h in range(1, 8)}
        assert max(r["leakage_audit"][p]["max_training_target_day"].values()) <= 69  # never trained on internal-test or external days
        assert r["leakage_audit"][p]["max_training_target_day"]["dev"] <= 55
        assert r["consistency_checks"]["frozen_base"][p]["display_values_identical"] == 5000 * 2 * 7 * 5
        assert r["consistency_checks"]["dev_median_reproduces_committed_validation"][p]["identical"]
    assert r["consistency_checks"]["q20_q80_h1_h2_identical_to_forecast_1_0"]
    assert r["hyperparameters"]["num_boost_round"] == 400 and r["hyperparameters"]["learning_rate"] == 0.05  # frozen, untuned
    assert r["code_commit"] and not r["code_commit"].endswith("+dirty")


@needs_ext
def test_extension_hyperparameters_and_features_equal_the_frozen_framework():
    from ldr.forecasting import features as FF
    from ldr.forecasting.models import PARAMS, ROUNDS

    r = json.loads((FC / "quantile_extension_report.json").read_text(encoding="utf-8"))
    hp = dict(r["hyperparameters"])
    assert hp.pop("num_boost_round") == ROUNDS and hp.pop("note")
    assert hp == PARAMS and r["features"] == list(FF.FEATURES)


@needs_ext
def test_quantile_evaluation_is_complete_and_valid():
    ev = pl.read_csv(FC / "quantile_extension_eval.csv")
    dec = ev.filter(pl.col("quantile_label").is_in(LABELS))
    for target in ("observed_sales_observable_days", "evaluation_demand_all_days"):
        for seg in ("validation", "internal_test", "external"):
            for p in ("raw", "recovered"):
                g = dec.filter((pl.col("target") == target) & (pl.col("segment") == seg) & (pl.col("pipeline") == p))
                assert g.height == 5 * 8, (target, seg, p)  # five decision quantiles × (seven horizons + pooled)
                assert set(g["horizon"].unique()) == set(range(8))
    assert (ev["pinball_loss"] >= 0).all() and ev["coverage"].is_between(0, 1).all() and (ev["n_scored"] > 0).all()
    assert (ev["coverage_strict"] <= ev["coverage"] + 1e-12).all()
    np.testing.assert_allclose(ev["coverage_gap"].to_numpy(), (ev["coverage"] - ev["quantile"]).to_numpy(), atol=1e-12)
    # the frozen median is evaluated, not refitted
    assert set(dec.filter(pl.col("quantile_label") == "q50")["model_version"].unique()) == {"forecast-1.0"}
    assert set(dec.filter(pl.col("quantile_label") != "q50")["model_version"].unique()) == {"forecast-1.1"}
    # both pipelines are scored on the same observations
    k = ["target", "segment", "horizon", "quantile_label"]
    a = dec.filter(pl.col("pipeline") == "raw").sort(k)
    b = dec.filter(pl.col("pipeline") == "recovered").sort(k)
    assert a["n_scored"].to_list() == b["n_scored"].to_list()
    np.testing.assert_allclose(a["mean_observed"].to_numpy(), b["mean_observed"].to_numpy())


@needs_ext
def test_decision_quantiles_are_ordered_non_negative_and_reuse_the_frozen_median():
    disp = pl.read_parquet(FC / "newsvendor_quantiles_display.parquet").sort("origin_day", "horizon", "store_id", "product_id")
    frozen = pl.read_parquet(FC / "forecast_display.parquet").sort("origin_day", "horizon", "store_id", "product_id")
    assert disp.height == frozen.height == 5000 * 2 * 7 and set(disp["horizon"].unique()) == set(range(1, 8))
    h1 = pl.read_parquet(FC / "newsvendor_quantiles_h1.parquet")
    assert h1.height == 5000 * 27 and h1["origin_day"].min() == 69 and h1["origin_day"].max() == 95 and (h1["horizon"] == 1).all()
    for df in (disp, h1):
        for p in ("raw", "recovered"):
            st = df.select([f"{p}_{lab}" for lab in LABELS]).to_numpy()
            assert not np.isnan(st).any() and (st >= 0).all()
            assert (np.diff(st, axis=1) >= -1e-6).all(), "decision quantiles cross"
    for p in ("raw", "recovered"):
        assert disp[f"{p}_q50"].to_list() == frozen[f"{p}_q50"].to_list()  # Q50 is the Phase 3 median, bit for bit


# ------------------------------------------------------------------ simulation grid
@needs_sim
def test_cost_ratio_mapping_recorded_by_the_run():
    r = json.loads((SIM / "simulation_report.json").read_text(encoding="utf-8"))
    assert [m["cost_ratio"] for m in r["cost_ratio_mapping"]] == list(COST_RATIOS)
    for m in r["cost_ratio_mapping"]:
        assert m["forecast_quantile"] == pytest.approx(critical_ratio(m["cost_ratio"]), abs=1e-15) and m["quantile"] == quantile_name(m["cost_ratio"])
    assert r["version"] == "sim-1.1" and r["burn_in"] == 7 and r["primary_lead_time"] == 1 and r["issuing"] == "FEFO"
    assert r["shelf_lives"] == [1, 3, 5, 7] and r["n_series"] == 5000
    assert r["bootstrap"]["n_boot"] == 1000 and "series" in r["bootstrap"]["unit"]
    assert r["code_commit"] and not r["code_commit"].endswith("+dirty")


@needs_sim
def test_forty_cell_grid_is_complete_for_every_demand_regime():
    g = _grid()
    runs = pl.read_csv(SIM / "scenario_results.csv", infer_schema_length=None).filter((pl.col("lead_time") == 1) & (pl.col("pipeline") != "REV"))
    regimes = [("B", "external", "NONE"), ("B", "internal", "NONE"), *[("A", "internal", i) for i in ("NONE", "LOW", "MEDIUM", "HIGH")]]
    assert g.height == len(regimes) * 20
    for reg, win, inten in regimes:
        c = g.filter((pl.col("regime") == reg) & (pl.col("window") == win) & (pl.col("intensity") == inten))
        assert sorted(zip(c["cost_ratio"], c["shelf_life"])) == sorted((r, s) for r in COST_RATIOS for s in SHELF_LIVES)
        rr = runs.filter((pl.col("regime") == reg) & (pl.col("window") == win) & (pl.col("intensity") == inten))
        assert rr.height == 40 and sorted(rr["pipeline"].unique()) == ["raw", "recovered"]  # 2 pipelines × 5 cost ratios × 4 shelf lives
        assert c["n_series"].n_unique() == 1 and (c["n_series"][0] == 5000) == (reg == "B")
    assert set(g["quantile"].unique()) == {"Q20", "Q33.3", "Q50", "Q66.7", "Q80"}
    assert [quantile_name(float(r)) for r in g["cost_ratio"]] == g["quantile"].to_list()


@needs_sim
def test_business_metrics_are_internally_consistent():
    g = _grid()
    sc = pl.read_csv(SIM / "scenario_results.csv", infer_schema_length=None)
    runs = sc.filter(pl.col("pipeline") != "REV")
    assert (runs["demand"] > 0).all(), "NTC denominator must be positive"
    assert (runs["lost"] >= 0).all() and (runs["spoilage"] >= 0).all() and (runs["orders"] >= 0).all()
    assert runs["fill_rate"].is_between(0, 1).all()
    np.testing.assert_allclose((runs["fill_rate"] + runs["lost_sales_rate"]).to_numpy(), 1.0, atol=1e-9)
    np.testing.assert_allclose(runs["ntc_normalized"].to_numpy(), (runs["ntc"] / runs["demand"]).to_numpy(), rtol=1e-9)
    np.testing.assert_allclose(runs["ntc"].to_numpy(), (runs["cost_ratio"] * runs["lost"] + runs["spoilage"]).to_numpy(), rtol=1e-9)
    np.testing.assert_allclose(runs["spoilage_per_demand"].to_numpy(), (runs["spoilage"] / runs["demand"]).to_numpy(), rtol=1e-9)
    # raw and recovered face identical demand in every scenario
    d = runs.pivot(on="pipeline", index="scenario_id", values="demand")
    assert (d["raw"] == d["recovered"]).all()
    # ΔNTC% from the two NTC values, its sign convention, and the CI-based verdict
    np.testing.assert_allclose(g["delta_ntc_pct"].to_numpy(), 100 * ((g["ntc_raw"] - g["ntc_recovered"]) / g["ntc_raw"]).to_numpy(), rtol=1e-9)
    assert ((g["delta_ntc_pct"] > 0) == (g["ntc_recovered"] < g["ntc_raw"])).all()
    assert (g["ci95_low"] <= g["ci95_high"]).all()
    assert [V.ci_verdict(lo, hi) for lo, hi in zip(g["ci95_low"], g["ci95_high"])] == g["verdict"].to_list()
    cmp_rows = sc.filter(pl.col("pipeline") == "REV")
    np.testing.assert_allclose(cmp_rows["delta_ntc_pct"].to_numpy(), 100 * cmp_rows["rev"].to_numpy(), rtol=1e-9)


@needs_sim
def test_bootstrap_interval_is_reproducible_from_the_paired_series_results():
    g = _grid()
    sr = pl.read_parquet(SIM / "series_results_L1.parquet")
    for sid in ("B-external-NONE-R1.0-S3-L1", "B-internal-NONE-R4.0-S1-L1", "A-internal-NONE-R0.25-S7-L1"):
        s = sr.filter(pl.col("scenario_id") == sid)
        row = g.filter(pl.col("scenario_id") == sid).row(0, named=True)
        assert s.height == row["n_series"] and (s["demand_raw"] == s["demand_recovered"]).all()  # paired: one row per store-SKU, same demand
        b = V.bootstrap_delta_ntc(s["lost_raw"], s["spoilage_raw"], s["lost_recovered"], s["spoilage_recovered"], s["demand_raw"], row["cost_ratio"],
                                  n_boot=row["n_boot"], seed=row["bootstrap_seed"])
        assert b["delta_ntc_pct"] == pytest.approx(row["delta_ntc_pct"], rel=1e-9)
        assert b["ci95"] == pytest.approx([row["ci95_low"], row["ci95_high"]], rel=1e-9)
        assert b["ntc_raw"] == pytest.approx(row["ntc_raw"], rel=1e-9) and b["verdict"] == row["verdict"]


# ------------------------------------------------------------------ daily ordering artifacts
def _export_module():
    spec = importlib.util.spec_from_file_location("ldr_export_daily", REPO_ROOT / "scripts" / "export_daily_trajectories.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@needs_sim
@pytest.mark.parametrize("window,ratio,shelf", [("external", 1.0, 3), ("external", 4.0, 1), ("internal", 0.25, 7), ("internal", 2.0, 5)])
def test_every_daily_order_replays_exactly_from_the_committed_inputs(window, ratio, shelf):
    ex = _export_module()
    keys, demand, up = ex.load_inputs()
    assert len(keys["store_id"]) == 5000 and demand.shape == (5000, 27)
    res = ex.replay(demand, up, window, ratio, shelf)
    np.testing.assert_array_equal(res["raw"].demand, res["recovered"].demand)
    sr = pl.read_parquet(SIM / "series_results_L1.parquet").filter(pl.col("scenario_id") == f"B-{window}-NONE-R{ratio}-S{shelf}-L1").sort("store_id", "product_id")
    assert sr["store_id"].to_list() == keys["store_id"].tolist()
    for p in ("raw", "recovered"):
        tot = res[p].totals()
        for k in ("lost", "spoilage", "sales", "orders"):
            np.testing.assert_allclose(tot[k], sr[f"{k}_{p}"].to_numpy(), rtol=1e-9, atol=1e-9)
        r = res[p]
        assert (r.orders >= 0).all()
        np.testing.assert_allclose(r.orders[:, :-1], np.maximum(0, r.order_up_to[:, :-1] - r.inventory_position[:, :-1]))  # Q = max(0, S − IP), every day
        np.testing.assert_allclose(r.received[:, 1:], r.orders[:, :-1])  # one-day lead time


@needs_sim
def test_reference_daily_orders_and_portfolio_totals_match_the_grid():
    ref = pl.read_parquet(SIM / "daily_orders_reference.parquet")
    assert ref.height == 5000 * 14 * 5 and set(ref["shelf_life"].unique()) == {3} and ref["day"].min() == 83 and ref["day"].max() == 96
    assert ref.group_by("scenario_id").len()["len"].to_list() == [5000 * 14] * 5
    g = _grid()
    dp = pl.read_csv(SIM / "daily_portfolio.csv")
    for sid in ref["scenario_id"].unique():
        row = g.filter(pl.col("scenario_id") == sid).row(0, named=True)
        sc = ref.filter((pl.col("scenario_id") == sid) & pl.col("scored"))
        assert sc.height == 5000 * 7  # seven-day burn-in excluded
        for p in ("raw", "recovered"):
            assert sc[f"lost_{p}"].sum() == pytest.approx(row[f"lost_{p}"], rel=1e-4)
            assert sc[f"spoilage_{p}"].sum() == pytest.approx(row[f"spoilage_{p}"], rel=1e-4, abs=1e-3)
            d = dp.filter((pl.col("scenario_id") == sid) & (pl.col("pipeline") == p) & pl.col("scored"))
            assert d.height == 7 and d["lost"].sum() == pytest.approx(row[f"lost_{p}"], rel=1e-9)
        o = ref.filter(pl.col("scenario_id") == sid)
        for p in ("raw", "recovered"):
            assert (o[f"order_{p}"] >= 0).all()
    assert dp.group_by("scenario_id", "pipeline").agg(pl.col("scored").sum())["scored"].is_in([7, 13]).all()  # scored days: external 7, internal 13


@needs_sim
def test_no_monetary_amounts_in_generated_results():
    """Economics are normalized and relative: no generated result may state an amount of money."""
    import re

    money = re.compile(r"(?:AED|USD|EUR|INR|\$|€|₹)\s?\d|\d[\d,.]*\s?(?:AED|USD|EUR|INR|dirhams?|dollars?)\b", re.I)
    paths = [SIM / "simulation_report.json", FC / "quantile_extension_report.json", SIM / "business_value_grid.csv",
             REPO_ROOT / "docs" / "results_final_phase.md", ARTIFACTS_DIR / "reports" / "final_phase" / "final_phase_summary.json"]
    for path in paths:
        if path.exists():
            hits = money.findall(path.read_text(encoding="utf-8"))
            assert not hits, f"{path.name} states a monetary amount: {hits[:3]}"
    doc = REPO_ROOT / "docs" / "results_final_phase.md"
    if doc.exists():
        t = doc.read_text(encoding="utf-8")
        assert "normalized, relative, counterfactual and scenario-based" in t and "None is an AED/USD" in t


@pytest.mark.skipif(not (REPO_ROOT / "docs" / "results_final_phase.md").exists(), reason="final-phase report not generated")
def test_final_phase_report_matches_the_result_artifacts():
    """The report is generated, not typed: its headline numbers must equal the artifacts'."""
    summary = json.loads((ARTIFACTS_DIR / "reports" / "final_phase" / "final_phase_summary.json").read_text(encoding="utf-8"))
    sim = json.loads((SIM / "simulation_report.json").read_text(encoding="utf-8"))
    assert summary["simulation"]["experiment_id"] == sim["experiment_id"]
    g = _grid()
    for name, (reg, win) in {"Regime B · external holdout": ("B", "external"), "Regime B · internal test": ("B", "internal"),
                             "Regime A · known demand": ("A", "internal")}.items():
        c = g.filter((pl.col("regime") == reg) & (pl.col("window") == win) & (pl.col("intensity") == "NONE"))
        v = summary["primary_grid"][name]
        assert (v["cells"], v["lower"], v["higher"], v["unclear"]) == (
            c.height, int((c["verdict"] == "recovered lower cost").sum()), int((c["verdict"] == "recovered higher cost").sum()),
            int((c["verdict"] == "no clear difference").sum()))
        assert v["delta_max"] == pytest.approx(c["delta_ntc_pct"].max())
    text = (REPO_ROOT / "docs" / "results_final_phase.md").read_text(encoding="utf-8")
    ref = g.filter(pl.col("scenario_id") == summary["reference_cell"]["scenario_id"]).row(0, named=True)
    assert f"{ref['delta_ntc_pct']:+.1f}% [{ref['ci95_low']:+.1f}, {ref['ci95_high']:+.1f}]" in text
    assert sim["experiment_id"] in text and summary["verdict"] in text
    figs = sorted(p.name for p in (ARTIFACTS_DIR / "reports" / "final_phase" / "figures").glob("*.png"))
    assert len(figs) == 7 and all(f in text for f in figs if f != "fig2_pinball_by_horizon.png") and "fig2_pinball_by_horizon.png" in text
