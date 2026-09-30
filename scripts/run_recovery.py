"""Phase 4: controlled demand recovery (methodology v2 §7–§10).

Usage:  python scripts/run_recovery.py

Steps:
1. Fit the three methods on TRAIN days.
2. Build the episode library (TRAIN+VALIDATION).
3. Run 5 validation masking replications (seeds 2000–2004).
4. Select the method and freeze it.
5. Calibrate conformal intervals on validation.
6. Run the final test masking (seed 3000, INTERNAL TEST days).
7. Recover natural stockouts for every day.
8. Compute ρ_DS on natural stockout days.
9. Assign Recovery Confidence.

Laptop safety: 3 threads, a RAM guard, and a cool-down pause between heavy steps.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from ldr.utils.resources import ResourceGuard, apply_thread_limits

apply_thread_limits()

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from ldr.data.cube import load_cohort_cube, work_dir  # noqa: E402
from ldr.evaluation.decoupling import decoupling_score  # noqa: E402
from ldr.evaluation.metrics import summary  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.recovery import features as F  # noqa: E402
from ldr.recovery.conformal import CONFIDENCE_EXPLANATION, Conformal, coverage, relative_uncertainty  # noqa: E402
from ldr.recovery.engine import masked_evaluation, recover_natural  # noqa: E402
from ldr.recovery.masking import EpisodeLibrary  # noqa: E402
from ldr.recovery.methods import METHODS  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT  # noqa: E402

VAL_DAYS = np.arange(56, 70)
TEST_DAYS = np.arange(70, 90)
MASK_SEEDS = [2000 + r for r in range(5)]
TEST_SEED = 3000
OUT = ARTIFACTS_DIR / "recovery"
CKPT = ARTIFACTS_DIR / "model_checkpoints" / "recovery"
VERSION = "recovery-1.0"
COOLDOWN_S = 15


def cool(msg: str) -> None:
    print(msg, flush=True)
    time.sleep(COOLDOWN_S)


def stratified(cube, res, level: str) -> dict:
    out = {}
    for col in ("volume_tier", "stockout_tier", "city_id", "first_category_id"):
        key = getattr(cube, col)[res[f"{level}_series"]]
        out[col] = {str(k): summary(res[f"{level}_true"][key == k], res[f"{level}_pred"][key == k]) for k in np.unique(key)}
    return out


def pooled(results: list[dict]) -> dict:
    return {k: np.concatenate([r[k] for r in results]) for k in results[0]}


def main() -> None:
    prov = provenance()
    t_start = time.perf_counter()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    cube = load_cohort_cube()
    y, so = F.window(cube)
    OUT.mkdir(parents=True, exist_ok=True)
    CKPT.mkdir(parents=True, exist_ok=True)
    report: dict = {"version": VERSION, "cohort_id": cm["cohort_id"], "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    with ResourceGuard() as guard:
        prof = F.fit_profiles(cube)
        methods = {}
        for cls in METHODS:
            t = time.perf_counter()
            m = cls().fit(cube, prof, y, so)
            methods[m.name] = m
            guard.check()
            cool(f"fitted {m.name} in {time.perf_counter() - t:.0f}s")
        report["fit_info"] = {k: getattr(m, "fit_info_", {}) for k, m in methods.items()}

        lib = EpisodeLibrary.build(cube)
        report["masking_library"] = lib.summary
        eligible = ~so.any(2)

        # ---- validation masking replications
        val = {k: [] for k in methods}
        for seed in MASK_SEEDS:
            mask = lib.generate(eligible, VAL_DAYS, seed)
            for k, m in methods.items():
                val[k].append(masked_evaluation(m, cube, prof, y, so, mask))
            guard.check()
            print(f"validation masking seed {seed}: {int(mask.any(2).sum())} masked days, {int(mask.sum())} hours", flush=True)
        report["validation"] = {}
        for k in methods:
            reps = [{"hourly": summary(r["hour_true"], r["hour_pred"]), "daily": summary(r["day_true"], r["day_pred"])} for r in val[k]]
            P = pooled(val[k])
            report["validation"][k] = {
                "replications": reps,
                "pooled": {"hourly": summary(P["hour_true"], P["hour_pred"]), "daily": summary(P["day_true"], P["day_pred"])},
                "replication_sd": {lvl: {mt: float(np.std([r[lvl][mt] for r in reps], ddof=1)) for mt in ("wape", "wpe", "mae")}
                                   for lvl in ("hourly", "daily")},
                "stratified_daily": stratified(cube, P, "day"),
            }

        # ---- selection (frozen before any test evaluation)
        ranking = sorted(methods, key=lambda k: (report["validation"][k]["pooled"]["daily"]["wape"],
                                                 abs(report["validation"][k]["pooled"]["daily"]["wpe"])))
        selected = ranking[0]
        selection = {"selected_method": selected, "rule": "lowest validation daily WAPE on masked days (pooled over 5 replications); tie-break |WPE|",
                     "ranking": ranking, "frozen_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "validation_daily_wape": {k: report["validation"][k]["pooled"]["daily"]["wape"] for k in methods}}
        with open(OUT / "selection.json", "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(selection, indent=2) + "\n")

        # ---- conformal calibration on validation (all methods; the selected one drives confidence)
        conf = {}
        for k in methods:
            P = pooled(val[k])
            conf[k] = Conformal().fit(P["day_true"], P["day_pred"], P["day_rec"])
        cool(f"selected {selected}; conformal calibrated")

        # ---- final test masking (seed 3000), evaluated once
        mask_t = lib.generate(eligible, TEST_DAYS, TEST_SEED)
        report["internal_test"] = {}
        for k, m in methods.items():
            r = masked_evaluation(m, cube, prof, y, so, mask_t)
            lo, hi = conf[k].interval(r["day_pred"], r["day_rec"], r["day_observed_part"])
            width = hi - lo
            vt = cube.volume_tier[r["day_series"]]
            st = cube.stockout_tier[r["day_series"]]
            report["internal_test"][k] = {
                "hourly": summary(r["hour_true"], r["hour_pred"]), "daily": summary(r["day_true"], r["day_pred"]),
                "stratified_daily": stratified(cube, r, "day"),
                "conformal": {"qhat": conf[k].qhat, "delta": conf[k].delta, "n_calibration": conf[k].n_cal,
                              "nominal": 0.90, "empirical_coverage": coverage(r["day_true"], lo, hi),
                              "mean_width": float(width.mean()),
                              "mean_relative_width": float(np.mean(relative_uncertainty(lo, hi, r["day_pred"]))),
                              "width_by_volume_tier": {t: float(width[vt == t].mean()) for t in np.unique(vt)},
                              "width_by_stockout_tier": {t: float(width[st == t].mean()) for t in np.unique(st)},
                              "ru_thresholds_validation": list(conf[k].ru_thresholds)},
            }
        guard.check()
        cool(f"test masking evaluated: {int(mask_t.any(2).sum())} masked days")

        # ---- natural stockout recovery, all days
        daily_rec, rec_part = {}, {}
        for k, m in methods.items():
            rec_part[k], daily_rec[k] = recover_natural(m, cube, prof, y, so)
            np.save(work_dir() / f"recovered_daily_{k}.npy", daily_rec[k].astype(np.float32))
            guard.check()
        cool("natural recovery done")

    # ---- rho_DS (source-faithful, natural stockout days)
    N, D = cube.sale_amount.shape
    base = pl.DataFrame({
        "store_id": np.repeat(cube.store_id, D), "product_id": np.repeat(cube.product_id, D),
        "day": np.tile(np.arange(D), N), "holiday_flag": cube.holiday_flag.ravel().astype(int),
        "stock_hour6_22_cnt": cube.stock_hour6_22_cnt.ravel().astype(int), "sale_amount": cube.sale_amount.ravel().astype(float),
    })
    rho = {}
    for window_name, lo_d, hi_d in (("days_0_89", 0, 89), ("internal_test_70_89", 70, 89)):
        frame = base.filter((pl.col("day") >= lo_d) & (pl.col("day") <= hi_d))
        rho[window_name] = {"raw_sales": decoupling_score(frame.with_columns(pl.col("sale_amount").alias("recovered_daily_demand")))}
        for k in methods:
            rd = daily_rec[k].ravel()
            f2 = frame.with_columns(pl.Series("recovered_daily_demand", rd[(base["day"] >= lo_d).to_numpy() & (base["day"] <= hi_d).to_numpy()]))
            rho[window_name][k] = decoupling_score(f2)
        for v in rho[window_name].values():
            v.pop("spec", None)
    report["rho_ds"] = rho

    # ---- Recovery Confidence for the selected method on natural stockout days
    c = conf[selected]
    rp = rec_part[selected]
    obs_part = cube.sale_amount - (y * so).sum(2)
    censored = so.any(2)
    lo, hi = c.interval(daily_rec[selected], rp, obs_part)
    ru = np.where(censored, relative_uncertainty(lo, hi, daily_rec[selected]), np.nan)
    lo = np.where(censored, lo, cube.sale_amount)
    hi = np.where(censored, hi, cube.sale_amount)
    ref = np.zeros(D, bool)
    ref[70:90] = True
    med_ru = np.array([np.nanmedian(ru[i, ref & censored[i]]) if (ref & censored[i]).any() else np.nan for i in range(N)])
    series_conf = np.where(np.isnan(med_ru), "NOT_NEEDED", c.confidence(np.nan_to_num(med_ru, nan=0)))
    report["recovery_confidence"] = {
        "method": selected, "ru_thresholds": list(c.ru_thresholds), "reference_days": [70, 89],
        "series_counts": {k: int(v) for k, v in zip(*np.unique(series_conf, return_counts=True))},
        "explanations": CONFIDENCE_EXPLANATION,
    }
    report["runtime_seconds"] = round(time.perf_counter() - t_start, 1)
    report["resource_usage"] = guard.summary()

    # ---- compact artifacts
    day_tbl = pl.DataFrame({
        "store_id": np.repeat(cube.store_id, D), "product_id": np.repeat(cube.product_id, D), "day": np.tile(np.arange(D), N),
        "observed_sales": cube.sale_amount.ravel(), "censored": censored.ravel(),
        "stockout_hours_window": so.sum(2).ravel().astype(np.int8),
        **{f"recovered_{k}": daily_rec[k].ravel().astype(np.float32) for k in methods},
        "recovered_selected_lower": lo.ravel().astype(np.float32), "recovered_selected_upper": hi.ravel().astype(np.float32),
        "relative_uncertainty": ru.ravel().astype(np.float32),
    })
    day_tbl.write_parquet(OUT / "daily_recovery.parquet", compression="zstd", compression_level=19)
    dvs_valid = np.full(N, 90 * 16)
    dvs_instock = (~so[:, :90]).sum((1, 2))
    series_tbl = pl.DataFrame({
        "store_id": cube.store_id, "product_id": cube.product_id, "city_id": cube.city_id,
        "first_category_id": cube.first_category_id, "volume_tier": cube.volume_tier, "stockout_tier": cube.stockout_tier,
        "observed_total_0_89": cube.sale_amount[:, :90].sum(1), "recovered_total_0_89": daily_rec[selected][:, :90].sum(1),
        "censored_days_0_89": censored[:, :90].sum(1), "dvs_instock_hours": dvs_instock, "dvs_valid_hours": dvs_valid,
        "dvs": 100 * dvs_instock / dvs_valid, "median_ru_70_89": med_ru, "recovery_confidence": series_conf,
    }).with_columns(((pl.col("recovered_total_0_89") - pl.col("observed_total_0_89")) / pl.col("observed_total_0_89").replace(0, None)).alias("recovery_gap_share"))
    series_tbl.write_csv(OUT / "series_recovery.csv")
    with open(OUT / "recovery_report.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, default=float) + "\n")

    # ---- checkpoints (compact)
    methods["gbm"].model_.save_model(str(CKPT / "gbm_recovery.txt"))
    t = methods["tobit"]
    with open(CKPT / "tobit_recovery.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"beta": t.beta_.tolist(), "sigma": t.sigma_, "cont_mean": t.mu_.tolist(), "cont_sd": t.sd_.tolist(),
                            "fit_info": t.fit_info_, "version": VERSION}, indent=2) + "\n")
    np.savez_compressed(CKPT / "seasonal_profiles.npz", profile=prof.profile, dow_factor=prof.dow_factor,
                        series_mean_daily=prof.series_mean_daily, store_id=cube.store_id, product_id=cube.product_id)
    with open(CKPT / "conformal.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({k: {"qhat": v.qhat, "delta": v.delta, "n_cal": v.n_cal, "ru_thresholds": list(v.ru_thresholds)} for k, v in conf.items()}, indent=2) + "\n")

    register(ExperimentRecord(
        phase=4, stage="demand_recovery", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=MASK_SEEDS[0],
        config={"methods": list(methods), "mask_seeds": MASK_SEEDS, "test_seed": TEST_SEED, "val_days": [56, 69], "test_days": [70, 89],
                "library": lib.summary, "selection_rule": selection["rule"], "version": VERSION},
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cm["cohort_id"], cohort_hash=cm["cohort_hash"],
        recovery_model=selected, recovery_version=VERSION, masking_version="episode-library-1.0", provenance=prov,
        notes="Validation masking (5 reps), frozen selection, conformal calibration, test masking (seed 3000), natural recovery, rho_DS.",
    ))
    print(json.dumps({k: {"val_daily": report["validation"][k]["pooled"]["daily"], "test_daily": report["internal_test"][k]["daily"],
                          "coverage": report["internal_test"][k]["conformal"]["empirical_coverage"]} for k in methods}, indent=1, default=float))
    print("selected", selected, "runtime", report["runtime_seconds"], "s", guard.summary())


if __name__ == "__main__":
    main()
