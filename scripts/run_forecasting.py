"""Phase 5: parallel raw vs recovered 7-day LightGBM quantile forecasting (methodology v2 §11).

Usage:  python scripts/run_forecasting.py

Pipeline A (raw daily sales) and Pipeline B (recovered daily demand from the frozen selected
recovery method) share every feature, hyperparameter, seed, origin and evaluation mask.
- Dev fit: targets in TRAIN; evaluated on VALIDATION origins 55–62.
- Final fit: targets in TRAIN ∪ VALIDATION; evaluated on INTERNAL TEST origins 69–82 and the
  EXTERNAL origin 89.
- Forecasts are also produced for the simulation origins 68–95.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone

from ldr.utils.resources import ResourceGuard, apply_thread_limits

apply_thread_limits()

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from ldr.data.cube import load_cohort_cube, work_dir  # noqa: E402
from ldr.data.splits import complete_origins  # noqa: E402
from ldr.evaluation.metrics import summary  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.forecasting import features as FF  # noqa: E402
from ldr.forecasting.divergence import divergence  # noqa: E402
from ldr.forecasting.models import (  # noqa: E402
    CR_QUANTILES,
    DISPLAY_QUANTILES,
    HORIZONS,
    POLICY_HORIZONS,
    isotonic_rows,
    model_grid,
    pinball,
    train_one,
)
from ldr.recovery.features import window  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT  # noqa: E402

OUT = ARTIFACTS_DIR / "forecast"
VERSION = "forecast-1.0"
FIRST_ORIGIN = FF.MIN_HISTORY - 1  # 27
LAST_DAY = 96
VAL_ORIGINS = complete_origins(56, 69)
ITEST_ORIGINS = complete_origins(70, 89)
EXT_ORIGINS = complete_origins(90, 96)
PRED_ORIGINS = list(range(55, 96))  # validation display + simulation (68-95)


def qkey(q: float, h: int) -> str:
    return f"q{q:.4f}_h{h}"


def fit_predict(signal, inp, grid, train_last_target: int, pred_origins, log, save_prefix: str | None = None) -> dict:
    """Train each (q, h) model on origins with targets ≤ train_last_target; predict (N, 97) by origin."""
    N = signal.shape[0]
    preds = {}
    for i, (q, h) in enumerate(grid):
        tr = list(range(FIRST_ORIGIN, train_last_target - h + 1))
        model = train_one(FF.build(signal, inp, tr, h), FF.targets(signal, tr, h), q, h)
        po = [T for T in pred_origins if T + h <= LAST_DAY]
        arr = np.full((N, LAST_DAY + 1), np.nan, np.float32)
        arr[:, po] = model.predict(FF.build(signal, inp, po, h), num_threads=3).reshape(len(po), N).T
        preds[qkey(q, h)] = arr
        preds.setdefault("_hashes", {})[qkey(q, h)] = hashlib.sha256(model.model_to_string().encode()).hexdigest()[:16]
        if save_prefix and h in POLICY_HORIZONS:  # needed to re-forecast Regime A censored histories
            (work_dir() / "models").mkdir(parents=True, exist_ok=True)
            model.save_model(str(work_dir() / "models" / f"{save_prefix}_{qkey(q, h)}.txt"))
        if (i + 1) % 10 == 0:
            log(f"  {i + 1}/{len(grid)} models")
            time.sleep(5)  # cool-down
    return preds


def monotone(preds: dict) -> int:
    """Isotonic correction across all available quantile levels per horizon. Returns #rows changed."""
    changed = 0
    for h in HORIZONS:
        levels = sorted(q for q in (*DISPLAY_QUANTILES, *CR_QUANTILES) if qkey(q, h) in preds)
        stack = np.stack([preds[qkey(q, h)] for q in levels], -1)  # (N, D, L)
        flat = stack.reshape(-1, len(levels))
        ok = ~np.isnan(flat).any(1)
        fixed = flat.copy()
        fixed[ok] = isotonic_rows(flat[ok])
        changed += int((np.abs(fixed[ok] - flat[ok]) > 1e-9).any(1).sum())
        fixed = fixed.reshape(stack.shape)
        for j, q in enumerate(levels):
            preds[qkey(q, h)] = np.maximum(fixed[..., j], 0).astype(np.float32)
    return changed


def evaluate(preds_a, preds_b, sale, observable, origins, tiers) -> dict:
    out = {"by_horizon": {}, "overall": {}, "by_volume_tier": {}, "by_stockout_tier": {}, "interval_80": {}}
    ys, pa, pb, vt, st, hh = [], [], [], [], [], []
    for h in HORIZONS:
        yh, ah, bh, ch = [], [], [], []
        for T in origins:
            m = observable[:, T + h]
            yh.append(sale[m, T + h])
            ah.append(preds_a[qkey(0.5, h)][m, T])
            bh.append(preds_b[qkey(0.5, h)][m, T])
            ch.append(np.flatnonzero(m))
        y, a, b, idx = map(np.concatenate, (yh, ah, bh, ch))
        out["by_horizon"][h] = {"raw": summary(y, a), "recovered": summary(y, b), "n_scored": int(len(y))}
        if qkey(0.1, h) in preds_a:
            cov = {}
            for name, P in (("raw", preds_a), ("recovered", preds_b)):
                lo = np.concatenate([P[qkey(0.1, h)][observable[:, T + h], T] for T in origins])
                hi = np.concatenate([P[qkey(0.9, h)][observable[:, T + h], T] for T in origins])
                cov[name] = {"coverage_q10_q90": float(((y >= lo) & (y <= hi)).mean()),
                             "pinball_q50": pinball(y, a if name == "raw" else b, 0.5)}
            out["interval_80"][h] = cov
        ys.append(y), pa.append(a), pb.append(b), vt.append(tiers[0][idx]), st.append(tiers[1][idx]), hh.append(np.full(len(y), h))
    y, a, b, vt, st = map(np.concatenate, (ys, pa, pb, vt, st))
    out["overall"] = {"raw": summary(y, a), "recovered": summary(y, b)}
    for name, key in (("by_volume_tier", vt), ("by_stockout_tier", st)):
        out[name] = {str(k): {"raw": summary(y[key == k], a[key == k]), "recovered": summary(y[key == k], b[key == k])} for k in np.unique(key)}
    out["scoring"] = "target days observable (no stockout 06:00-21:59); identical mask for both pipelines"
    return out


def divergence_summary(preds_a, preds_b, origins, tiers) -> dict:
    out = {}
    for h in HORIZONS:
        a = np.concatenate([preds_a[qkey(0.5, h)][:, T] for T in origins])
        b = np.concatenate([preds_b[qkey(0.5, h)][:, T] for T in origins])
        absd, reld, mat = divergence(a, b)
        out[h] = {"share_material": float(mat.mean()), "mean_abs": float(absd.mean()), "median_rel": float(np.median(reld)),
                  "mean_signed_rec_minus_raw": float((b - a).mean())}
    return out


def main() -> None:
    prov = provenance()
    t0 = time.perf_counter()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))["selected_method"]
    cube = load_cohort_cube()
    _, so = window(cube)
    inp = FF.ForecastInputs.from_cube(cube, so)
    signals = {"raw": cube.sale_amount.astype(np.float64),
               "recovered": np.load(work_dir() / f"recovered_daily_{sel}.npy").astype(np.float64)}
    obs = ~so.any(2)
    sale = cube.sale_amount.astype(np.float64)
    tiers = (cube.volume_tier, cube.stockout_tier)
    OUT.mkdir(parents=True, exist_ok=True)

    def log(m):
        print(m, flush=True)

    report = {"version": VERSION, "cohort_id": cm["cohort_id"], "recovery_method_for_pipeline_B": sel,
              "hyperparameters": "fixed (ldr.forecasting.models.PARAMS, 400 rounds), identical for both pipelines"}
    dev, final = {}, {}
    with ResourceGuard() as guard:
        for p, sig in signals.items():
            log(f"[{p}] dev models")
            dev[p] = fit_predict(sig, inp, model_grid(dev=True), 55, VAL_ORIGINS, log)
            guard.check()
            log(f"[{p}] final models")
            final[p] = fit_predict(sig, inp, model_grid(dev=False), 69, PRED_ORIGINS, log, save_prefix=f"final_{p}")
            report.setdefault("monotone_rows_corrected", {})[p] = monotone(final[p])
            guard.check()
            time.sleep(10)
    report["validation"] = evaluate(dev["raw"], dev["recovered"], sale, obs, VAL_ORIGINS, tiers)
    report["internal_test"] = evaluate(final["raw"], final["recovered"], sale, obs, ITEST_ORIGINS, tiers)
    report["external"] = evaluate(final["raw"], final["recovered"], sale, obs, EXT_ORIGINS, tiers)
    report["divergence"] = {"internal_test": divergence_summary(final["raw"], final["recovered"], ITEST_ORIGINS, tiers),
                            "external": divergence_summary(final["raw"], final["recovered"], EXT_ORIGINS, tiers)}
    report["model_hashes"] = {p: final[p].pop("_hashes") for p in final}
    for p in dev:
        dev[p].pop("_hashes", None)
    report["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    report["resource_usage"] = guard.summary()
    report["generated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for p in final:
        np.savez_compressed(work_dir() / f"forecasts_{p}.npz", **final[p])
    # compact display table: last complete internal-test origin (82) and the external origin (89), all horizons
    rows = []
    N = cube.n
    for T in (ITEST_ORIGINS[-1], EXT_ORIGINS[0]):
        for h in HORIZONS:
            d = {"store_id": cube.store_id, "product_id": cube.product_id, "origin_day": np.full(N, T), "horizon": np.full(N, h),
                 "target_day": np.full(N, T + h), "target_observed": sale[:, T + h], "target_observable": obs[:, T + h]}
            for p in final:
                for q in DISPLAY_QUANTILES:
                    d[f"{p}_q{int(round(q * 100)):02d}"] = final[p][qkey(q, h)][:, T]
            rows.append(pl.DataFrame(d))
    disp = pl.concat(rows)
    absd, reld, mat = divergence(disp["raw_q50"].to_numpy(), disp["recovered_q50"].to_numpy())
    disp = disp.with_columns(pl.Series("abs_divergence", absd), pl.Series("rel_divergence", reld), pl.Series("material_divergence", mat))
    disp.write_parquet(OUT / "forecast_display.parquet", compression="zstd", compression_level=19)
    with open(OUT / "forecast_report.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, default=float) + "\n")
    register(ExperimentRecord(
        phase=5, stage="forecasting", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=4000,
        config={"grid_final": model_grid(False), "grid_dev": model_grid(True), "val_origins": VAL_ORIGINS,
                "itest_origins": ITEST_ORIGINS, "ext_origins": EXT_ORIGINS, "features": list(FF.FEATURES), "version": VERSION},
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cm["cohort_id"], cohort_hash=cm["cohort_hash"],
        recovery_model=sel, recovery_version="recovery-1.0", forecast_model="lightgbm_quantile_direct7",
        forecast_version=VERSION, provenance=prov, notes="Raw vs recovered pipelines, identical protocol.",
    ))
    for seg in ("validation", "internal_test", "external"):
        o = report[seg]["overall"]
        print(seg, "raw", {k: round(v, 4) for k, v in o["raw"].items() if k in ("wape", "wpe")},
              "rec", {k: round(v, 4) for k, v in o["recovered"].items() if k in ("wape", "wpe")})
    print("runtime", report["runtime_seconds"], guard.summary())


if __name__ == "__main__":
    main()
