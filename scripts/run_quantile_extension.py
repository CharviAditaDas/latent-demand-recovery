"""Final phase, step 1: Newsvendor decision-quantile extension of the frozen LightGBM framework.

Usage:  python scripts/run_quantile_extension.py

What it does (forecast-1.1, D-032/D-033):
- Reuses the frozen forecast-1.0 procedure unchanged (features, hyperparameters, training origins,
  seeds scheme) and fits direct quantile models at the exact critical ratios 0.20, 1/3, 2/3 and
  0.80 for all seven horizons, for Pipeline A (raw sales) and Pipeline B (recovered demand).
- Reuses the frozen q0.50 as the fifth decision level. Nothing is interpolated or substituted.
- Evaluates every decision quantile with pinball loss and empirical coverage on the same
  observable-target scoring mask as Phase 3, and inspects quantile crossing.
- Never touches the frozen Phase 3 artifacts (``forecast_report.json``, ``forecast_display.parquet``).

The frozen forecast-1.0 working cache (not committed) is rebuilt from the frozen procedure when
absent and is always verified against the committed model hashes / display forecasts.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from ldr.utils.resources import ResourceGuard, apply_thread_limits

apply_thread_limits()

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402

from ldr.data.cube import load_cohort_cube, work_dir  # noqa: E402
from ldr.evaluation.metrics import summary  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.forecasting import features as FF  # noqa: E402
from ldr.forecasting.models import (  # noqa: E402
    CR_QUANTILES,
    DISPLAY_QUANTILES,
    HORIZONS,
    NV_DISPLAY,
    NV_LABEL,
    NV_LEVELS,
    NV_QUANTILES,
    PARAMS,
    POLICY_HORIZONS,
    ROUNDS,
    coverage,
    decision_set,
    model_grid,
    nv_grid,
    nv_seed,
    pinball,
    seed_for,
    train_one,
)
from ldr.recovery.features import window  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT  # noqa: E402

OUT = ARTIFACTS_DIR / "forecast"
VERSION = "forecast-1.1"
BASE_VERSION = "forecast-1.0"
PIPELINES = ("raw", "recovered")
LABELS = tuple(NV_LABEL[q] for q in NV_LEVELS)  # q20, q33, q50, q67, q80
DISPLAY_ORIGINS = (82, 89)  # same origins as forecast_display.parquet
SIM_ORIGINS = list(range(69, 96))  # every decision day of the simulation windows (h = 1)
DEV_LAST_TARGET, FINAL_LAST_TARGET = 55, 69  # last training target day: TRAIN / TRAIN ∪ VALIDATION


def frozen_module():
    """The frozen Phase 3 entry point, imported as a library (its ``main`` is not run)."""
    spec = importlib.util.spec_from_file_location("ldr_run_forecasting", Path(__file__).with_name("run_forecasting.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_signals(cube, sel: str) -> dict:
    """Pipeline targets. Recovered demand is the frozen Phase 2 output (never refitted here)."""
    path = work_dir() / f"recovered_daily_{sel}.npy"
    if not path.exists():  # restore the working cache from the committed frozen artifact
        dr = pl.read_parquet(ARTIFACTS_DIR / "recovery" / "daily_recovery.parquet")
        n, d = cube.sale_amount.shape
        assert dr.height == n * d and (dr["day"].to_numpy().reshape(n, d) == np.arange(d)).all()
        assert (dr["store_id"].to_numpy().reshape(n, d)[:, 0] == cube.store_id).all()
        assert (dr["product_id"].to_numpy().reshape(n, d)[:, 0] == cube.product_id).all()
        np.save(path, dr[f"recovered_{sel}"].to_numpy().reshape(n, d).astype(np.float32))
    return {"raw": cube.sale_amount.astype(np.float64), "recovered": np.load(path).astype(np.float64)}


def ensure_frozen(rf, signals: dict, inp, frep: dict, log) -> tuple[dict, dict]:
    """Frozen forecast-1.0 final forecasts (monotone-corrected), rebuilt if the cache is absent.

    Returns the forecasts and a verification record. A rebuilt model must reproduce the committed
    hash exactly; cached forecasts must reproduce the committed display forecasts exactly.
    """
    out, ver = {}, {}
    legacy = sorted(set(DISPLAY_QUANTILES) | set(CR_QUANTILES))
    for p, sig in signals.items():
        path = work_dir() / f"forecasts_{p}.npz"
        models_ok = all((work_dir() / "models" / f"final_{p}_{rf.qkey(q, h)}.txt").exists() for q in legacy for h in POLICY_HORIZONS)
        if path.exists() and models_ok:
            out[p] = dict(np.load(path))
            ver[p] = {"source": "cache"}
        else:
            log(f"[{p}] rebuilding frozen {BASE_VERSION} models (cache absent)")
            preds = rf.fit_predict(sig, inp, model_grid(dev=False), FINAL_LAST_TARGET, rf.PRED_ORIGINS, log, save_prefix=f"final_{p}")
            hashes = preds.pop("_hashes")
            bad = [k for k, v in hashes.items() if frep["model_hashes"][p].get(k) != v]
            if bad:
                raise RuntimeError(f"frozen {BASE_VERSION} models not reproduced for {p}: {bad[:5]}")
            rf.monotone(preds)
            np.savez_compressed(path, **preds)
            out[p] = preds
            ver[p] = {"source": "rebuilt", "model_hashes_match_committed": len(hashes)}
    disp = pl.read_parquet(OUT / "forecast_display.parquet").sort("origin_day", "horizon", "store_id", "product_id")
    for p in out:
        n_checked = 0
        for (T, h), g in disp.group_by(["origin_day", "horizon"], maintain_order=True):
            for q in DISPLAY_QUANTILES:
                a = g[f"{p}_q{int(round(q * 100)):02d}"].to_numpy()
                b = out[p][rf.qkey(q, h)][:, T]
                if not np.array_equal(a, b):
                    raise RuntimeError(f"frozen forecasts differ from forecast_display.parquet ({p}, origin {T}, h {h}, q {q})")
                n_checked += len(a)
        ver[p]["display_values_identical"] = n_checked
    return out, ver


def fit_predict(signal, inp, grid, seeds, train_last_target: int, pred_origins, log, save_prefix: str | None = None) -> tuple[dict, dict, dict]:
    """Train each (q, h) model on origins with targets ≤ ``train_last_target`` and predict by origin.

    Identical to the frozen ``fit_predict`` except that the seed is passed explicitly. Returns raw
    predictions keyed ``<label>_h<h>``, model hashes and the training-window audit.
    """
    n = signal.shape[0]
    preds, hashes, audit = {}, {}, {}
    for i, (q, h) in enumerate(grid):
        tr = list(range(FF.MIN_HISTORY - 1, train_last_target - h + 1))
        assert max(tr) + h <= train_last_target, "training target beyond the allowed segment"
        model = train_one(FF.build(signal, inp, tr, h), FF.targets(signal, tr, h), q, h, seed=seeds(q, h))
        po = [T for T in pred_origins if T + h <= 96]
        arr = np.full((n, 97), np.nan, np.float32)
        arr[:, po] = model.predict(FF.build(signal, inp, po, h), num_threads=3).reshape(len(po), n).T
        key = f"{NV_LABEL[q]}_h{h}"
        preds[key] = arr
        hashes[key] = hashlib.sha256(model.model_to_string().encode()).hexdigest()[:16]
        audit[key] = {"first_origin": tr[0], "last_origin": tr[-1], "last_target_day": tr[-1] + h, "seed": seeds(q, h)}
        if save_prefix and h in POLICY_HORIZONS:  # Regime A re-forecasts censored histories with these models
            (work_dir() / "models").mkdir(parents=True, exist_ok=True)
            model.save_model(str(work_dir() / "models" / f"{save_prefix}_{key}.txt"))
        if (i + 1) % 7 == 0:
            log(f"  {i + 1}/{len(grid)} models")
    return preds, hashes, audit


def build_decision_set(raw: dict, q50_by_h: dict) -> tuple[dict, dict]:
    """Decision quantiles per horizon around the frozen median, plus crossing diagnostics."""
    out, diag = {}, {}
    for h in HORIZONS:
        r = {lab: raw[f"{lab}_h{h}"].astype(np.float64) for lab in ("q20", "q33", "q67", "q80")}
        q50 = q50_by_h[h].astype(np.float64)
        fixed = decision_set(r["q20"], r["q33"], q50, r["q67"], r["q80"])
        ok = ~np.isnan(np.stack([*r.values(), q50], -1)).any(-1)
        changed = np.zeros(ok.shape, bool)
        shift = []
        for lab, f in zip(LABELS, fixed):
            out[f"{lab}_h{h}"] = f.astype(np.float32)
            if lab != "q50":
                d = np.abs(f - r[lab])[ok]
                changed[ok] |= d > 1e-9
                shift.append(d)
        diag[h] = {
            "n_forecasts": int(ok.sum()),
            "share_q20_above_q33": float((r["q20"] > r["q33"])[ok].mean()),
            "share_q33_above_q50": float((r["q33"] > q50)[ok].mean()),
            "share_q67_below_q50": float((r["q67"] < q50)[ok].mean()),
            "share_q67_above_q80": float((r["q67"] > r["q80"])[ok].mean()),
            "share_negative_raw_forecast": float(np.mean([(r[lab] < 0)[ok].mean() for lab in r])),
            "share_forecasts_adjusted": float(changed[ok].mean()),
            "mean_abs_adjustment": float(np.mean(np.concatenate(shift))),
            "max_abs_adjustment": float(np.max(np.concatenate(shift))),
        }
    return out, diag


def evaluate(dec: dict, raw_models: dict, frozen: dict | None, truth, use, origins, rf) -> list[dict]:
    """Pinball loss and empirical coverage of every decision quantile against ``truth`` on the days in ``use``.

    The primary target is observed sales on observable target days (the Phase 3 scoring mask).
    """
    rows = []
    levels = [(NV_LABEL[q], q, VERSION if q != 0.50 else BASE_VERSION) for q in NV_LEVELS]
    extra = [(f"q{int(round(q * 100)):02d}", q) for q in DISPLAY_QUANTILES if q != 0.50] if frozen is not None else []
    for p in PIPELINES:
        pooled: dict = {}
        for h in HORIZONS:
            mask = [use[:, T + h] for T in origins]
            y = np.concatenate([truth[m, T + h] for m, T in zip(mask, origins)])
            for lab, q, src in levels:
                pred = np.concatenate([dec[p][f"{lab}_h{h}"][m, T] for m, T in zip(mask, origins)])
                unadj = np.concatenate([raw_models[p][f"{lab}_h{h}"][m, T] for m, T in zip(mask, origins)]) if lab != "q50" else pred
                pooled.setdefault((lab, q, src), []).append((y, pred, unadj))
                rows.append(_eval_row(p, h, lab, q, src, y, pred, unadj))
            for lab, q in extra:  # frozen display levels: calibration context only (existing models)
                pred = np.concatenate([frozen[p][rf.qkey(q, h)][m, T] for m, T in zip(mask, origins)])
                pooled.setdefault((lab, q, BASE_VERSION), []).append((y, pred, pred))
                rows.append(_eval_row(p, h, lab, q, BASE_VERSION, y, pred, pred))
        for (lab, q, src), parts in pooled.items():
            y, pred, unadj = (np.concatenate(a) for a in zip(*parts))
            rows.append(_eval_row(p, 0, lab, q, src, y, pred, unadj))
    return rows


def _eval_row(p, h, lab, q, src, y, pred, unadj) -> dict:
    return {"pipeline": p, "horizon": h, "quantile_label": lab, "quantile": q, "model_version": src, "n_scored": int(len(y)),
            "pinball_loss": pinball(y, pred, q), "coverage": coverage(y, pred), "coverage_strict": float(np.mean(y < pred)),
            "coverage_gap": coverage(y, pred) - q, "mean_forecast": float(np.mean(pred)), "mean_observed": float(np.mean(y)),
            "pinball_loss_unadjusted": pinball(y, unadj, q)}


def main() -> None:
    prov = provenance()
    t0 = time.perf_counter()
    rf = frozen_module()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))["selected_method"]
    frep = json.loads((OUT / "forecast_report.json").read_text(encoding="utf-8"))
    cube = load_cohort_cube()
    assert cube.n == cm["n_series"] == 5000, "the frozen 5,000-series cohort is required"
    _, so = window(cube)
    inp = FF.ForecastInputs.from_cube(cube, so)
    signals = load_signals(cube, sel)
    obs = ~so.any(2)
    sale = cube.sale_amount.astype(np.float64)

    def log(m):
        print(m, flush=True)

    raw_final, raw_dev, hashes, audit = {}, {}, {}, {}
    with ResourceGuard() as guard:
        frozen, frozen_check = ensure_frozen(rf, signals, inp, frep, log)
        guard.check()
        dev_grid = [(0.50, h) for h in HORIZONS] + nv_grid()

        def dev_seed(q, h):
            return seed_for(q, h) if q == 0.50 else nv_seed(q, h)

        for p, sig in signals.items():
            log(f"[{p}] final extension models (targets ≤ day {FINAL_LAST_TARGET})")
            raw_final[p], h_final, a_final = fit_predict(sig, inp, nv_grid(), nv_seed, FINAL_LAST_TARGET, rf.PRED_ORIGINS, log, save_prefix=f"nv_final_{p}")
            guard.check()
            log(f"[{p}] dev extension models (targets ≤ day {DEV_LAST_TARGET})")
            raw_dev[p], h_dev, a_dev = fit_predict(sig, inp, dev_grid, dev_seed, DEV_LAST_TARGET, rf.VAL_ORIGINS, log)
            hashes[p] = {"final": h_final, "dev": h_dev}
            audit[p] = {"final": a_final, "dev": a_dev}
            guard.check()

    # ---- checks against the frozen Phase 3 run
    checks = {"frozen_base": frozen_check}
    same = {}
    for p in PIPELINES:  # q0.20 / q0.80 at h = 1, 2 are the same models as in forecast-1.0
        for q, lab in ((0.20, "q20"), (0.80, "q80")):
            for h in POLICY_HORIZONS:
                same[f"{p}_{lab}_h{h}"] = hashes[p]["final"][f"{lab}_h{h}"] == frep["model_hashes"][p][rf.qkey(q, h)]
    checks["q20_q80_h1_h2_identical_to_forecast_1_0"] = all(same.values())
    val_repro = {}
    for p in PIPELINES:  # the dev median must reproduce the committed validation accuracy exactly
        ys, ps = [], []
        for h in HORIZONS:
            for T in rf.VAL_ORIGINS:
                m = obs[:, T + h]
                ys.append(sale[m, T + h])
                ps.append(raw_dev[p][f"q50_h{h}"][m, T])
        s = summary(np.concatenate(ys), np.concatenate(ps))
        ref = frep["validation"]["overall"][p]
        val_repro[p] = {"wape": s["wape"], "committed_wape": ref["wape"], "identical": bool(np.isclose(s["wape"], ref["wape"], rtol=0, atol=1e-12)
                                                                                         and np.isclose(s["wpe"], ref["wpe"], rtol=0, atol=1e-12))}
    checks["dev_median_reproduces_committed_validation"] = val_repro
    if not (checks["q20_q80_h1_h2_identical_to_forecast_1_0"] and all(v["identical"] for v in val_repro.values())):
        raise RuntimeError(f"extension is not consistent with the frozen {BASE_VERSION} run: {json.dumps(checks, default=str)[:600]}")

    # ---- decision sets (frozen median reused) and crossing diagnostics
    dec_final, dec_dev, crossing = {}, {}, {}
    for p in PIPELINES:
        dec_final[p], cf = build_decision_set(raw_final[p], {h: frozen[p][rf.qkey(0.50, h)] for h in HORIZONS})
        dec_dev[p], cd = build_decision_set(raw_dev[p], {h: raw_dev[p][f"q50_h{h}"] for h in HORIZONS})
        crossing[p] = {"final": cf, "dev": cd}
        for h in HORIZONS:  # hard validity checks on what the policy will use
            stack = np.stack([dec_final[p][f"{lab}_h{h}"] for lab in LABELS], -1)
            ok = ~np.isnan(stack).any(-1)
            assert (np.diff(stack[ok], axis=1) >= -1e-6).all(), "decision quantiles cross"
            assert (stack[ok] >= 0).all(), "negative decision quantile"
            assert np.array_equal(dec_final[p][f"q50_h{h}"], frozen[p][rf.qkey(0.50, h)], equal_nan=True), "q50 is not the frozen median"
            for T in SIM_ORIGINS if h == 1 else ():
                assert ok[:, T].all(), f"missing h=1 forecast at decision origin {T}"

    # ---- evaluation
    seg = {"validation": (dec_dev, raw_dev, None, rf.VAL_ORIGINS, "dev fit (targets in TRAIN)"),
           "internal_test": (dec_final, raw_final, frozen, rf.ITEST_ORIGINS, "final fit (targets in TRAIN ∪ VALIDATION)"),
           "external": (dec_final, raw_final, frozen, rf.EXT_ORIGINS, "final fit (targets in TRAIN ∪ VALIDATION)")}
    # Two targets. (1) PRIMARY, the Phase 3 rule: observed sales on observable target days, where demand is
    # genuinely known. (2) DIAGNOSTIC: the Regime B evaluation demand on every target day (observed sales on
    # observable days, frozen recovered demand otherwise). It is reconstructed, not ground truth, and on
    # censored days it is the signal Pipeline B is trained on; it shows calibration against the demand the
    # simulation actually realizes.
    d_eval = np.where(obs, sale, signals["recovered"])
    targets = {"observed_sales_observable_days": (sale, obs), "evaluation_demand_all_days": (d_eval, np.ones_like(obs))}
    rows = []
    for tname, (truth, use) in targets.items():
        for name, (dec, rawm, frz, origins, fit) in seg.items():
            for r in evaluate(dec, rawm, frz, truth, use, origins, rf):
                rows.append({"target": tname, "segment": name, "fit": fit, **r})
    ev = pl.DataFrame(rows).with_columns(pl.col("quantile_label").replace_strict({**NV_DISPLAY, "q10": "Q10", "q25": "Q25", "q75": "Q75", "q90": "Q90"}).alias("quantile_name"))

    # ---- artifacts
    OUT.mkdir(parents=True, exist_ok=True)
    for p in PIPELINES:
        np.savez_compressed(work_dir() / f"forecasts_nv_{p}.npz", **dec_final[p], **{f"raw_{k}": v for k, v in raw_final[p].items()})
    ev.write_csv(OUT / "quantile_extension_eval.csv")
    n = cube.n
    frames = []
    for T in DISPLAY_ORIGINS:
        for h in HORIZONS:
            d = {"store_id": cube.store_id, "product_id": cube.product_id, "origin_day": np.full(n, T, np.int16), "horizon": np.full(n, h, np.int16),
                 "target_day": np.full(n, T + h, np.int16)}
            for p in PIPELINES:
                for lab in LABELS:
                    d[f"{p}_{lab}"] = dec_final[p][f"{lab}_h{h}"][:, T]
            frames.append(pl.DataFrame(d))
    pl.concat(frames).write_parquet(OUT / "newsvendor_quantiles_display.parquet", compression="zstd", compression_level=19)
    frames = []
    for T in SIM_ORIGINS:
        d = {"store_id": cube.store_id, "product_id": cube.product_id, "origin_day": np.full(n, T, np.int16), "horizon": np.full(n, 1, np.int16),
             "target_day": np.full(n, T + 1, np.int16)}
        for p in PIPELINES:
            for lab in LABELS:
                d[f"{p}_{lab}"] = dec_final[p][f"{lab}_h1"][:, T]
        frames.append(pl.DataFrame(d))
    pl.concat(frames).write_parquet(OUT / "newsvendor_quantiles_h1.parquet", compression="zstd", compression_level=19)

    pooled = ev.filter(pl.col("horizon") == 0)
    report = {
        "version": VERSION, "base_version": BASE_VERSION, "cohort_id": cm["cohort_id"], "n_series": cube.n,
        "recovery_method_for_pipeline_B": sel,
        "quantiles": {NV_DISPLAY[NV_LABEL[q]]: q for q in NV_LEVELS},
        "new_quantiles": [NV_DISPLAY[NV_LABEL[q]] for q in NV_QUANTILES], "reused_quantile": "Q50 (frozen forecast-1.0 median, not refitted)",
        "horizons": list(HORIZONS), "pipelines": list(PIPELINES),
        "framework": "direct multi-horizon LightGBM quantile regression; no interpolation, no nearest-level substitution",
        "hyperparameters": {**PARAMS, "num_boost_round": ROUNDS, "note": "identical to forecast-1.0; no tuning; no early stopping"},
        "features": list(FF.FEATURES), "seeds": "4000 + slot·10 + h (slots of 0.20/0.3333/0.6667/0.80 in forecast-1.0), identical across pipelines",
        "fits": {"dev": f"targets ≤ day {DEV_LAST_TARGET} (TRAIN), evaluated on VALIDATION origins {rf.VAL_ORIGINS[0]}–{rf.VAL_ORIGINS[-1]}",
                 "final": f"targets ≤ day {FINAL_LAST_TARGET} (TRAIN ∪ VALIDATION), evaluated on INTERNAL TEST origins {rf.ITEST_ORIGINS[0]}–{rf.ITEST_ORIGINS[-1]} "
                          f"and EXTERNAL origin {rf.EXT_ORIGINS[0]}; used by the policy at origins {SIM_ORIGINS[0]}–{SIM_ORIGINS[-1]} (h = 1)"},
        "leakage_audit": {p: {k: {kk: max(v["last_target_day"] for v in a.values()) for kk, a in audit[p].items()} for k in ("max_training_target_day",)} for p in PIPELINES},
        "training_windows": audit, "model_hashes": hashes, "consistency_checks": checks,
        "crossing": crossing,
        "crossing_rule": "L2 projection of the four new levels onto q20 ≤ q33 ≤ q50 ≤ q67 ≤ q80 with the frozen q50 held fixed; floor at 0 (D-033)",
        "scoring": {"observed_sales_observable_days": "PRIMARY (Phase 3 rule): target days with no stockout 06:00-21:59, observed sales as truth; identical mask "
                                                      "for both pipelines. Observable days exclude stockout days, which tend to be higher-demand days.",
                    "evaluation_demand_all_days": "DIAGNOSTIC: Regime B evaluation demand on every target day (observed sales if observable, frozen recovered demand "
                                                  "otherwise). Reconstructed, not ground truth; on censored days it is the signal Pipeline B is trained on."},
        "coverage_definition": "share of scored observations ≤ the quantile forecast (coverage_strict uses <)",
        "evaluation_pooled_over_horizons": pooled.select("target", "segment", "pipeline", "quantile_name", "quantile", "model_version", "n_scored", "pinball_loss",
                                                         "coverage", "coverage_strict", "coverage_gap").to_dicts(),
        "selection_statement": "No model, hyperparameter or feature was selected using these metrics or any inventory outcome.",
        "artifacts": ["quantile_extension_eval.csv", "newsvendor_quantiles_display.parquet", "newsvendor_quantiles_h1.parquet"],
        "runtime_seconds": round(time.perf_counter() - t0, 1), "resource_usage": guard.summary(),
        "code_commit": prov["commit"] + ("" if prov["clean"] else "+dirty"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    rec = ExperimentRecord(
        phase=5, stage="forecast_quantile_extension", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=4000,
        config={"grid_final": nv_grid(), "grid_dev": dev_grid, "quantiles": list(NV_LEVELS), "horizons": list(HORIZONS),
                "val_origins": rf.VAL_ORIGINS, "itest_origins": rf.ITEST_ORIGINS, "ext_origins": rf.EXT_ORIGINS, "sim_origins": SIM_ORIGINS,
                "features": list(FF.FEATURES), "params": PARAMS, "rounds": ROUNDS, "version": VERSION, "base_version": BASE_VERSION},
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cm["cohort_id"], cohort_hash=cm["cohort_hash"],
        recovery_model=sel, recovery_version="recovery-1.0", forecast_model="lightgbm_quantile_direct7", forecast_version=VERSION, provenance=prov,
        notes="Newsvendor decision quantiles Q20/Q33.3/Q66.7/Q80 for h = 1..7, raw and recovered; frozen Q50 reused; forecast-1.0 untouched.",
    )
    report["experiment_id"] = rec.experiment_id
    with open(OUT / "quantile_extension_report.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, default=float) + "\n")
    register(rec)
    print(pooled.filter(pl.col("model_version") == VERSION).select("target", "segment", "pipeline", "quantile_name", "pinball_loss", "coverage", "coverage_gap")
          .to_pandas().round(4).to_string())
    print("experiment", rec.experiment_id, "clean" if prov["clean"] else "DIRTY", "runtime", report["runtime_seconds"], guard.summary())


if __name__ == "__main__":
    main()
