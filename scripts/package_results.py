"""Phase 9: package validated research outputs into compact serving tables (artifacts/app/*.parquet).

Usage:  python scripts/package_results.py

The same tables feed Neon (scripts/ingest_neon.py) and the Streamlit app's offline fallback.
The indicators (DVS, Stockout Opportunity flags, Decision Risk) follow the explicit rules in
methodology v2 §15 and never form a black-box score.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import polars as pl

from ldr.experiments.registry import load_registry
from ldr.forecasting.divergence import material_change
from ldr.utils.paths import ARTIFACTS_DIR, REPORTS_DIR

APP = ARTIFACTS_DIR / "app"
DEFAULT_SCENARIO = "B-external-NONE-R1.0-S3-L1"


def w(df: pl.DataFrame, name: str) -> None:
    df.write_parquet(APP / f"{name}.parquet", compression="zstd", compression_level=19)


def main() -> None:
    APP.mkdir(parents=True, exist_ok=True)
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    prof = json.loads((REPORTS_DIR / "profiling" / "profile.json").read_text(encoding="utf-8"))
    date0 = date.fromisoformat(prof["split"]["date0"])
    members = pl.read_csv(ARTIFACTS_DIR / "cohort" / "cohort_members.csv")
    pop = pl.read_csv(ARTIFACTS_DIR / "cohort" / "population_tiers.csv")
    srec = pl.read_csv(ARTIFACTS_DIR / "recovery" / "series_recovery.csv")
    rrep = json.loads((ARTIFACTS_DIR / "recovery" / "recovery_report.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))["selected_method"]
    frep = json.loads((ARTIFACTS_DIR / "forecast" / "forecast_report.json").read_text(encoding="utf-8"))
    qrep = json.loads((ARTIFACTS_DIR / "forecast" / "quantile_extension_report.json").read_text(encoding="utf-8"))
    SIM = ARTIFACTS_DIR / "simulation"
    srep = json.loads((SIM / "simulation_report.json").read_text(encoding="utf-8"))

    # ---- dimension tables
    w(members.select("store_id", "city_id").unique("store_id").sort("store_id"), "stores")
    w(members.select("product_id", "management_group_id", "first_category_id", "second_category_id", "third_category_id").unique("product_id").sort("product_id"), "skus")
    ss = (members.select("store_id", "product_id", "volume_tier", "stockout_tier")
          .join(pop.select("store_id", "product_id", "trn_total_sales", pl.col("trn_so_share_window").alias("trn_stockout_share"), "trn_observable_day_share"), on=["store_id", "product_id"])
          .join(srec.select("store_id", "product_id", "dvs", "dvs_instock_hours", "dvs_valid_hours", "observed_total_0_89", "recovered_total_0_89",
                            "recovery_gap_share", "censored_days_0_89", pl.col("median_ru_70_89").alias("median_relative_uncertainty"), "recovery_confidence"),
                on=["store_id", "product_id"]).sort("store_id", "product_id"))
    w(ss, "store_skus")
    w(pl.DataFrame([{
        "cohort_id": cm["cohort_id"], "cohort_hash": cm["cohort_hash"], "cohort_version": cm["cohort_version"], "n_series": cm["n_series"],
        "population_eligible": cm["population_eligible"], "dataset_revision": cm["dataset_revision"],
        "dataset_sha256_train": cm["dataset_checksum"]["train"], "dataset_sha256_eval": cm["dataset_checksum"]["eval"],
        "seed": cm["config"]["seed"], "selection_rule": cm["selected_size_rule"], "selection_timestamp": cm["selection_timestamp_utc"],
        "code_commit": cm["code_commit"]}]), "cohorts")
    w(members.select(pl.lit(cm["cohort_id"]).alias("cohort_id"), "store_id", "product_id", "design_weight"), "cohort_members")
    rep = json.loads((ARTIFACTS_DIR / "cohort" / "representativeness.json").read_text(encoding="utf-8"))
    rows = [{"cohort_id": cm["cohort_id"], "dimension": dim, "level": lvl, "population_share": rep["population"][dim][lvl],
             "cohort_share": rep["cohort"][dim].get(lvl, 0.0)} for dim in rep["tvd"] for lvl in rep["population"][dim]]
    w(pl.DataFrame(rows), "cohort_representativeness")

    # ---- provenance
    reg = load_registry()
    sup_path = ARTIFACTS_DIR / "registry" / "supersessions.json"
    sup = json.loads(sup_path.read_text(encoding="utf-8")) if sup_path.exists() else {}
    for r in reg:  # append-only registry: supersession is applied at packaging time, never by editing records
        if r["experiment_id"] in sup:
            r["status"] = "superseded"
            r["notes"] = (r.get("notes") or "") + f" [SUPERSEDED by {sup[r['experiment_id']]['superseded_by']}: {sup[r['experiment_id']]['reason']}]"
    for r in reg:  # legacy (pre-v2) records lack strict provenance: never report them as clean
        if "clean" not in r:
            r["clean"] = False
            r["notes"] = (r.get("notes") or "") + " [legacy v1 record: strict provenance not evaluated; code was untracked at the time]"
    cols = ["experiment_id", "phase", "stage", "status", "dataset_revision", "dataset_checksum", "cohort_id", "cohort_hash", "seed",
            "recovery_model", "recovery_version", "forecast_model", "forecast_version", "masking_version", "simulation_version",
            "scenario_id", "assumptions_version", "config_hash", "code_commit", "clean", "execution_env", "run_timestamp",
            "results_location", "notes"]
    w(pl.DataFrame([{c: r.get(c) for c in cols} for r in reg], infer_schema_length=None).with_columns(
        pl.col("seed").cast(pl.Int64), pl.col("assumptions_version").cast(pl.Utf8)), "experiment_runs")
    exp_rec = next((r["experiment_id"] for r in reversed(reg) if r["stage"] == "demand_recovery"), None)
    exp_fc = next((r["experiment_id"] for r in reversed(reg) if r["stage"] == "forecasting"), None)
    mv = [{"model_version_id": f"recovery-{m}-1.0", "kind": "recovery", "name": m, "version": "recovery-1.0",
           "checkpoint_path": {"gbm": "artifacts/model_checkpoints/recovery/gbm_recovery.txt", "tobit": "artifacts/model_checkpoints/recovery/tobit_recovery.json",
                               "seasonal_profile": "artifacts/model_checkpoints/recovery/seasonal_profiles.npz"}[m],
           "content_hash": None, "experiment_id": exp_rec, "trained_on": "TRAIN days 0-55"} for m in rrep["validation"]]
    for p, hashes in frep["model_hashes"].items():
        for k, hsh in hashes.items():
            mv.append({"model_version_id": f"forecast-{p}-{k}-1.0", "kind": "forecast", "name": f"lightgbm_{p}_{k}", "version": "forecast-1.0",
                       "checkpoint_path": None, "content_hash": hsh, "experiment_id": exp_fc, "trained_on": "origins with targets in days 0-69"})
    for p, hashes in qrep["model_hashes"].items():  # forecast-1.1 decision-quantile models (final fit)
        for k, hsh in hashes["final"].items():
            mv.append({"model_version_id": f"forecast-{p}-{k}-1.1", "kind": "forecast", "name": f"lightgbm_{p}_{k}", "version": qrep["version"],
                       "checkpoint_path": None, "content_hash": hsh, "experiment_id": qrep["experiment_id"], "trained_on": "origins with targets in days 0-69"})
    w(pl.DataFrame(mv), "model_versions")

    # ---- recovery
    rr = []
    rho = rrep["rho_ds"]["internal_test_70_89"]
    for m in rrep["validation"]:
        for seg, blk in (("validation", rrep["validation"][m]["pooled"]), ("internal_test", rrep["internal_test"][m])):
            for lvl in ("hourly", "daily"):
                c = rrep["internal_test"][m]["conformal"] if seg == "internal_test" and lvl == "daily" else {}
                rr.append({"recovery_run_id": f"{m}-{seg}-{lvl}", "experiment_id": exp_rec, "method": m, "segment": seg, "level": lvl,
                           "wape": blk[lvl]["wape"], "wpe": blk[lvl]["wpe"], "mae": blk[lvl]["mae"], "n": blk[lvl]["n"],
                           "coverage_90": c.get("empirical_coverage"), "mean_interval_width": c.get("mean_width"),
                           "rho_ds": rho[m]["rho_ds"] if seg == "internal_test" else None,
                           "rho_ds_undefined_weight_share": rho[m]["undefined_weight_share"] if seg == "internal_test" else None,
                           "is_selected": m == sel})
    w(pl.DataFrame(rr, infer_schema_length=None), "recovery_runs")
    dr = pl.read_parquet(ARTIFACTS_DIR / "recovery" / "daily_recovery.parquet")
    seg_expr = (pl.when(pl.col("day") <= 55).then(pl.lit("TRAIN")).when(pl.col("day") <= 69).then(pl.lit("VALIDATION"))
                .when(pl.col("day") <= 89).then(pl.lit("INTERNAL_TEST")).otherwise(pl.lit("EXTERNAL")))
    w(dr.select("store_id", "product_id", pl.col("day").cast(pl.Int16),
                (pl.lit(date0) + pl.duration(days=pl.col("day"))).alias("date"), seg_expr.alias("segment"),
                "observed_sales", "censored", pl.col("stockout_hours_window").cast(pl.Int16).alias("stockout_hours"),
                pl.col("recovered_seasonal_profile").alias("recovered_seasonal"), "recovered_tobit", "recovered_gbm",
                pl.col("recovered_selected_lower").alias("recovered_lower"), pl.col("recovered_selected_upper").alias("recovered_upper"),
                "relative_uncertainty"), "recovery_results")

    # ---- forecast
    fr = []
    for seg in ("validation", "internal_test", "external"):
        blk = frep[seg]
        for p in ("raw", "recovered"):
            fr.append({"forecast_run_id": f"{seg}-all-{p}", "experiment_id": exp_fc, "segment": seg, "horizon": None, "breakdown": "overall",
                       "breakdown_level": "all", "pipeline": p, **{k: blk["overall"][p][k] for k in ("wape", "wpe", "mae")},
                       "n_scored": blk["overall"][p]["n"], "coverage_q10_q90": None})
            for h, hb in blk["by_horizon"].items():
                cov = blk.get("interval_80", {}).get(h, {}).get(p, {}).get("coverage_q10_q90")
                fr.append({"forecast_run_id": f"{seg}-h{h}-{p}", "experiment_id": exp_fc, "segment": seg, "horizon": int(h), "breakdown": "overall",
                           "breakdown_level": "all", "pipeline": p, **{k: hb[p][k] for k in ("wape", "wpe", "mae")}, "n_scored": hb["n_scored"],
                           "coverage_q10_q90": cov})
            for bname in ("by_volume_tier", "by_stockout_tier"):
                for lvl, lb in blk[bname].items():
                    fr.append({"forecast_run_id": f"{seg}-{bname}-{lvl}-{p}", "experiment_id": exp_fc, "segment": seg, "horizon": None,
                               "breakdown": bname, "breakdown_level": lvl, "pipeline": p, **{k: lb[p][k] for k in ("wape", "wpe", "mae")},
                               "n_scored": lb[p]["n"], "coverage_q10_q90": None})
    w(pl.DataFrame(fr, infer_schema_length=None), "forecast_runs")
    fd = pl.read_parquet(ARTIFACTS_DIR / "forecast" / "forecast_display.parquet")
    w(fd.with_columns(pl.col("origin_day").cast(pl.Int16), pl.col("horizon").cast(pl.Int16), pl.col("target_day").cast(pl.Int16)), "forecast_results")
    # decision-quantile extension (forecast-1.1): evaluation and the seven-horizon decision quantiles at the display origins
    qe = pl.read_csv(ARTIFACTS_DIR / "forecast" / "quantile_extension_eval.csv")
    w(qe.select("target", "segment", "pipeline", pl.col("horizon").cast(pl.Int16), "quantile_label", "quantile_name", "quantile", "model_version", "fit",
                pl.col("n_scored").cast(pl.Int32), "pinball_loss", "coverage", "coverage_strict", "coverage_gap", "mean_forecast", "mean_observed",
                "pinball_loss_unadjusted", pl.lit(qrep["experiment_id"]).alias("experiment_id")), "quantile_eval")
    w(pl.read_parquet(ARTIFACTS_DIR / "forecast" / "newsvendor_quantiles_display.parquet"), "forecast_quantile_extension")

    # ---- simulation
    sc = pl.read_csv(SIM / "scenario_results.csv", infer_schema_length=None)
    scen = sc.select("scenario_id", "regime", pl.col("window").alias("window_name"), "intensity", "cost_ratio", "critical_ratio",
                     "shelf_life", "lead_time", "scored_days").unique("scenario_id", maintain_order=True)
    w(scen, "scenarios")
    w(sc.filter(pl.col("pipeline") != "REV").select("scenario_id", "pipeline", "ntc", "demand", "sales", "lost", "spoilage", "received", "fill_rate",
                                                    "lost_sales_rate", "spoilage_rate", pl.col("exposure_mean_on_hand").alias("inventory_exposure"), "orders",
                                                    pl.col("n_series").cast(pl.Int32), "ntc_normalized", "spoilage_per_demand", "mean_daily_order"),
      "simulation_runs")
    w(sc.filter(pl.col("pipeline") == "REV").select("scenario_id", "rev", "rev_ci_low", "rev_ci_high", "share_series_rev_positive",
                                                    "share_decisions_material_order_change", "delta_lost", "delta_spoilage",
                                                    pl.col("n_series").cast(pl.Int32), "delta_ntc_pct", "delta_ntc_pct_ci_low", "delta_ntc_pct_ci_high", "verdict",
                                                    pl.col("n_boot").cast(pl.Int32), "mean_abs_order_diff", "rel_total_order_diff",
                                                    "share_orders_higher_recovered", "share_orders_lower_recovered"), "scenario_value")
    w(pl.read_csv(SIM / "daily_portfolio.csv").with_columns(pl.col("day").cast(pl.Int16)), "simulation_daily")
    w(pl.read_csv(SIM / "segment_results.csv", infer_schema_length=None).select(
        "scenario_id", "segment_type", pl.col("segment").cast(pl.Utf8), "n_series", "ntc_raw", "ntc_recovered", "rev", "fill_rate_raw",
        "fill_rate_recovered", "spoilage_rate_raw", "spoilage_rate_recovered"), "segment_results")
    sr = pl.read_parquet(SIM / "series_results_L1.parquet")
    w(sr.select("scenario_id", "store_id", "product_id", "ntc_raw", "ntc_recovered", "lost_raw", "lost_recovered", "spoilage_raw",
                "spoilage_recovered", "sales_raw", "sales_recovered", pl.col("demand_raw").alias("demand"), "received_raw", "received_recovered",
                pl.col("exposure_mean_on_hand_raw").alias("exposure_raw"), pl.col("exposure_mean_on_hand_recovered").alias("exposure_recovered"),
                "orders_raw", "orders_recovered"), "simulation_results")
    dec = pl.read_parquet(SIM / "decisions.parquet")
    w(dec, "decision_recommendations")
    wi = pl.read_parquet(SIM / "whatif_inputs.parquet")
    ren = {c: c.replace("R0.25", "r025").replace("R0.5", "r05").replace("R1.0", "r1").replace("R2.0", "r2").replace("R4.0", "r4") for c in wi.columns}
    w(wi.rename(ren).with_columns(pl.col("day").cast(pl.Int16)), "whatif_inputs")

    # ---- portfolio indicators (methodology v2 §15)
    d1 = dec.filter((pl.col("cost_ratio") == 1.0) & (pl.col("shelf_life") == 3))
    dq = {r: dec.filter((pl.col("cost_ratio") == r) & (pl.col("shelf_life") == 3)).select("store_id", "product_id", pl.col("recommended_order_recovered").alias(f"q_{r}"))
          for r in (0.25, 1.0, 4.0)}
    f1 = fd.filter((pl.col("origin_day") == 89) & (pl.col("horizon") == 1)).select("store_id", "product_id", pl.col("rel_divergence").alias("rel_divergence_h1"), pl.col("material_divergence"))
    dflt = sr.filter(pl.col("scenario_id") == DEFAULT_SCENARIO).select("store_id", "product_id", "ntc_raw", "ntc_recovered")
    pi = (ss.select("store_id", "product_id", "stockout_tier", "recovery_confidence", "observed_total_0_89", "recovered_total_0_89")
          .join(f1, on=["store_id", "product_id"]).join(d1.select("store_id", "product_id", "recommended_order_raw", "recommended_order_recovered", "material_order_change"), on=["store_id", "product_id"])
          .join(dq[0.25], on=["store_id", "product_id"]).join(dq[1.0], on=["store_id", "product_id"]).join(dq[4.0], on=["store_id", "product_id"])
          .join(dflt, on=["store_id", "product_id"]))
    gap = pi["recovered_total_0_89"].to_numpy() - pi["observed_total_0_89"].to_numpy()
    qr, qc = pi["recommended_order_raw"].to_numpy(), pi["recommended_order_recovered"].to_numpy()
    crs = (pi["q_4.0"].to_numpy() - pi["q_0.25"].to_numpy()) / np.maximum(pi["q_1.0"].to_numpy(), 1e-6)
    ntc_r, ntc_c = pi["ntc_raw"].to_numpy(), pi["ntc_recovered"].to_numpy()
    flags = {
        "flag_stockout_exposure": np.isin(pi["stockout_tier"].to_numpy(), ["Medium", "High"]),
        "flag_recovered_gt_observed": (gap >= 0.10 * pi["observed_total_0_89"].to_numpy()) | (gap / 90 >= 1.0),
        "flag_material_divergence": pi["material_divergence"].to_numpy(),
        "flag_order_change": pi["material_order_change"].to_numpy(),
        "flag_outcome_change": np.abs(ntc_r - ntc_c) / np.maximum(ntc_r, 1e-6) >= 0.10,
    }
    drivers = {
        "Recovery Confidence LOW": pi["recovery_confidence"].to_numpy() == "LOW",
        "material forecast divergence": flags["flag_material_divergence"],
        "high stockout exposure": pi["stockout_tier"].to_numpy() == "High",
        "raw vs recovered order differs materially": material_change(qr, qc),
        "order sensitive to cost ratio": crs >= 1.0,
    }
    n_drv = np.sum(list(drivers.values()), axis=0)
    major = np.abs(qc - qr) >= np.maximum(0.5 * qr, 1.0)
    dri = np.where((n_drv >= 2) | major, "HIGH", np.where(n_drv == 1, "MEDIUM", "LOW"))
    names = list(drivers)
    drv_text = ["; ".join([n for j, n in enumerate(names) if drivers[n][i]] + (["major order change"] if major[i] else [])) or "none"
                for i in range(pi.height)]
    out = pi.select("store_id", "product_id").with_columns(
        *[pl.Series(k, v) for k, v in flags.items()],
        pl.Series("opportunity_flags", np.sum(list(flags.values()), axis=0).astype(np.int16)),
        pl.Series("dri_level", dri), pl.Series("dri_drivers", drv_text),
        pl.Series("rel_divergence_h1", pi["rel_divergence_h1"].to_numpy()),
        pl.Series("order_change_rel", np.abs(qc - qr) / np.maximum(qr, 1e-6)),
        pl.Series("cost_ratio_sensitivity", crs), pl.Series("default_rev", (ntc_r - ntc_c) / np.maximum(np.abs(ntc_r), 1e-6)),
    )
    w(out, "portfolio_indicators")
    meta = {"cohort_id": cm["cohort_id"], "recovery_method": sel, "default_scenario": DEFAULT_SCENARIO, "date0": str(date0),
            "decision_day": "89", "decision_date": str(date0 + timedelta(days=89)), "external_first_date": str(date0 + timedelta(days=90)),
            "units": "normalized sales units (dataset global normalization)", "economics_label": "normalized, relative, counterfactual, scenario-based (not AED/USD)",
            "simulation_version": srep["version"], "simulation_experiment_id": srep["experiment_id"],
            "forecast_extension_version": qrep["version"], "forecast_extension_experiment_id": qrep["experiment_id"],
            "primary_lead_time": str(srep["primary_lead_time"]), "bootstrap_replicates": str(srep["bootstrap"]["n_boot"]),
            "ntc_definition": "NTC = (Cu x lost sales + Co x spoilage) / demand; delta NTC % = (NTC raw - NTC recovered) / NTC raw x 100"}
    w(pl.DataFrame({"key": list(meta), "value": [str(v) for v in meta.values()]}), "app_metadata")
    print({p.stem: round(p.stat().st_size / 1e6, 2) for p in sorted(APP.glob("*.parquet"))})
    print("DRI", dict(zip(*np.unique(dri, return_counts=True))), "flags", {k: int(v.sum()) for k, v in flags.items()})


if __name__ == "__main__":
    main()
