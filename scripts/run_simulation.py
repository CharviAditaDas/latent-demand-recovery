"""Phases 6–8: Newsvendor decisions, perishable simulation (Regimes A and B) and business value.

Usage:  python scripts/run_simulation.py

Every raw-vs-recovered comparison uses identical demand, window, shelf life, lead time, cost
ratio and initial state (zero on-hand, zero outstanding, 7-day unscored burn-in). Only the
forecast/demand signal differs. All results are normalized, relative, counterfactual and
scenario-based.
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
from ldr.economics import value as V  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.forecasting import features as FF  # noqa: E402
from ldr.forecasting.divergence import material_change  # noqa: E402
from ldr.forecasting.models import CR_QUANTILES, DISPLAY_QUANTILES, isotonic_rows  # noqa: E402
from ldr.inventory.policy import COST_RATIOS, quantile_for_ratio  # noqa: E402
from ldr.recovery import features as F  # noqa: E402
from ldr.recovery.checkpoints import load_method  # noqa: E402
from ldr.recovery.engine import recover_natural  # noqa: E402
from ldr.recovery.masking import EpisodeLibrary  # noqa: E402
from ldr.simulation.simulator import BURN_IN, VERSION, simulate  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT  # noqa: E402

OUT = ARTIFACTS_DIR / "simulation"
SHELF_LIVES = (1, 3, 5, 7)
LEAD_TIMES = (1, 2)
WINDOWS = {"internal": (70, 89), "external": (83, 96)}
PIPELINES = ("raw", "recovered")
REGIME_A_HISTORY = (42, 88)
INTENSITIES = ("NONE", "LOW", "MEDIUM", "HIGH")
DEFAULT = {"cost_ratio": 1.0, "shelf_life": 3, "lead_time": 1}


def qkey(q, h):
    return f"q{q:.4f}_h{h}"


def policy_inputs(fc: dict, w0: int, w1: int, ratio: float, L: int):
    """Order-up-to arrays indexed by window-local day (decision at the end of that day)."""
    days = np.arange(w0, w1 + 1)
    q = quantile_for_ratio(ratio)
    up1 = fc[qkey(q, 1)][:, days]
    if L == 1:
        return {"up_to_next": up1}
    return {"up_to_next": up1, "up_to_next2": fc[qkey(q, 2)][:, days], "median_next": fc[qkey(0.5, 1)][:, days]}


def run_pair(demand, fcs, w0, w1, ratio, S, L):
    """Simulate raw and recovered policies on the same demand. Returns {pipeline: SimResult}."""
    return {p: simulate(demand, shelf_life=S, lead_time=L, **policy_inputs(fcs[p], w0, w1, ratio, L)) for p in PIPELINES}


def summarize(res: dict, ratio: float, meta: dict, groups: dict | None = None, boot: bool = True) -> tuple[list, list]:
    """Pooled scenario rows (one per pipeline, plus REV) and per-series rows."""
    tot = {p: res[p].totals() for p in PIPELINES}
    ntc = {p: V.ntc(tot[p]["lost"], tot[p]["spoilage"], ratio) for p in PIPELINES}
    rows = []
    for p in PIPELINES:
        pooled = V.pooled(tot[p])
        rows.append({**meta, "pipeline": p, "ntc": float(ntc[p].sum()), **{k: pooled[k] for k in
                     ("demand", "sales", "lost", "spoilage", "received", "fill_rate", "lost_sales_rate", "spoilage_rate", "exposure_mean_on_hand", "orders")}})
    b = V.bootstrap_rev(tot["raw"]["lost"], tot["raw"]["spoilage"], tot["recovered"]["lost"], tot["recovered"]["spoilage"], ratio) if boot else {}
    order_change = material_change(res["raw"].scored(res["raw"].orders), res["recovered"].scored(res["recovered"].orders))
    rev_row = {**meta, "pipeline": "REV", "rev": float(V.rev(ntc["raw"].sum(), ntc["recovered"].sum())),
               "rev_ci_low": b.get("ci95", [np.nan])[0], "rev_ci_high": b.get("ci95", [np.nan, np.nan])[1],
               "share_series_rev_positive": b.get("share_series_rev_positive", np.nan),
               "share_decisions_material_order_change": float(order_change.mean()),
               "delta_lost": float(tot["recovered"]["lost"].sum() - tot["raw"]["lost"].sum()),
               "delta_spoilage": float(tot["recovered"]["spoilage"].sum() - tot["raw"]["spoilage"].sum())}
    rows.append(rev_row)
    per_series = {"ntc_raw": ntc["raw"], "ntc_recovered": ntc["recovered"],
                  **{f"{k}_{p}": tot[p][k] for p in PIPELINES for k in ("lost", "spoilage", "sales", "demand", "received", "exposure_mean_on_hand", "orders")}}
    seg_rows = []
    if groups:
        for gname, labels in groups.items():
            for g in np.unique(labels):
                m = labels == g
                seg_rows.append({**meta, "segment_type": gname, "segment": str(g), "n_series": int(m.sum()),
                                 "ntc_raw": float(ntc["raw"][m].sum()), "ntc_recovered": float(ntc["recovered"][m].sum()),
                                 "rev": float(V.rev(ntc["raw"][m].sum(), ntc["recovered"][m].sum())),
                                 "fill_rate_raw": float(tot["raw"]["sales"][m].sum() / max(tot["raw"]["demand"][m].sum(), 1e-12)),
                                 "fill_rate_recovered": float(tot["recovered"]["sales"][m].sum() / max(tot["recovered"]["demand"][m].sum(), 1e-12)),
                                 "spoilage_rate_raw": float(tot["raw"]["spoilage"][m].sum() / max(tot["raw"]["received"][m].sum(), 1e-12)),
                                 "spoilage_rate_recovered": float(tot["recovered"]["spoilage"][m].sum() / max(tot["recovered"]["received"][m].sum(), 1e-12))})
    return rows, per_series, seg_rows


def regime_a_forecasts(cube, prof, method, idx, mask, models, inp_full):
    """Re-forecast Regime A series from an artificially censored history using the frozen final models."""
    import lightgbm  # noqa: F401

    sub = cube.subset(idx)
    y, so = F.window(cube)
    y, so = y[idx], so[idx]
    m = mask[idx]
    lost_sales = np.where(m, y, 0).sum(2)
    ym = np.where(m, 0.0, y).astype(np.float32)
    sm = so | m
    sub.sales = sub.sales.copy()
    sub.status = sub.status.copy()
    sub.sales[:, :, 6:22] = ym
    sub.status[:, :, 6:22] = sm.astype(np.int8)
    sub.sale_amount = (cube.sale_amount[idx] - lost_sales).astype(np.float32)
    psub = F.Profiles(prof.profile[idx], prof.dow_factor[idx], prof.series_mean_daily[idx])  # frozen TRAIN profiles
    _, rec_daily = recover_natural(method, sub, psub, ym, sm)
    signals = {"raw": sub.sale_amount.astype(np.float64), "recovered": rec_daily}
    inp = FF.ForecastInputs.from_cube(sub, sm)
    origins = list(range(69, 89))
    levels = sorted(set(DISPLAY_QUANTILES) | set(CR_QUANTILES))
    fcs = {}
    for p in PIPELINES:
        out = {}
        for h in (1, 2):
            og = [T for T in origins if T + h <= 89]
            X = FF.build(signals[p], inp, og, h)
            stack = []
            for q in levels:
                pred = np.full((len(idx), 97), np.nan, np.float32)
                pred[:, og] = models[(p, q, h)].predict(X, num_threads=3).reshape(len(og), len(idx)).T
                stack.append(pred)
            st = np.stack(stack, -1)
            flat = st.reshape(-1, len(levels))
            ok = ~np.isnan(flat).any(1)
            flat[ok] = isotonic_rows(flat[ok])
            st = np.maximum(flat.reshape(st.shape), 0)
            for j, q in enumerate(levels):
                out[qkey(q, h)] = st[..., j]
        fcs[p] = out
    return fcs, float(m.sum()), float(lost_sales.sum())


def main() -> None:
    import lightgbm as lgb

    prov = provenance()
    t0 = time.perf_counter()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))["selected_method"]
    cube = load_cohort_cube()
    y, so = F.window(cube)
    obs = ~so.any(2)
    rec = np.load(work_dir() / f"recovered_daily_{sel}.npy").astype(np.float64)
    d_eval = np.where(obs, cube.sale_amount, rec)  # Regime B reconstructed-demand trajectory (not ground truth)
    fcs = {p: dict(np.load(work_dir() / f"forecasts_{p}.npz")) for p in PIPELINES}
    series_conf = pl.read_csv(ARTIFACTS_DIR / "recovery" / "series_recovery.csv").sort("store_id", "product_id")
    groups = {"volume_tier": cube.volume_tier, "stockout_tier": cube.stockout_tier,
              "category": cube.first_category_id.astype(str), "recovery_confidence": series_conf["recovery_confidence"].to_numpy()}
    OUT.mkdir(parents=True, exist_ok=True)
    scen_rows, seg_rows, series_frames = [], [], []
    keys = {"store_id": cube.store_id, "product_id": cube.product_id}

    with ResourceGuard() as guard:
        # ------------------------------------------------ Regime B
        for wname, (w0, w1) in WINDOWS.items():
            demand = d_eval[:, w0 : w1 + 1]
            for ratio in COST_RATIOS:
                for S in SHELF_LIVES:
                    for L in LEAD_TIMES:
                        res = run_pair(demand, fcs, w0, w1, ratio, S, L)
                        sid = f"B-{wname}-NONE-R{ratio}-S{S}-L{L}"
                        meta = {"scenario_id": sid, "regime": "B", "window": wname, "intensity": "NONE", "cost_ratio": ratio,
                                "critical_ratio": quantile_for_ratio(ratio), "shelf_life": S, "lead_time": L,
                                "scored_days": f"{w0 + BURN_IN}-{w1}"}
                        rows, per, seg = summarize(res, ratio, meta, groups if L == 1 else None)
                        scen_rows += rows
                        seg_rows += seg
                        if L == 1:
                            series_frames.append(pl.DataFrame({**keys, "scenario_id": sid, **per}))
            guard.check()
        print("Regime B done", round(time.perf_counter() - t0, 1), "s", flush=True)
        time.sleep(10)

        # ------------------------------------------------ Regime A (known demand, artificial censoring of history)
        idx = np.flatnonzero(obs[:, 70:90].all(1))
        lib = EpisodeLibrary.build(cube)
        incidence = so[:, :70].any(2).mean(1)
        levels_p = dict(zip(("LOW", "MEDIUM", "HIGH"), np.quantile(incidence, [0.25, 0.5, 0.75])))
        method = load_method(sel)
        prof = F.fit_profiles(cube)
        lv = sorted(set(DISPLAY_QUANTILES) | set(CR_QUANTILES))
        models = {(p, q, h): lgb.Booster(model_file=str(work_dir() / "models" / f"final_{p}_{qkey(q, h)}.txt"))
                  for p in PIPELINES for q in lv for h in (1, 2)}
        known = cube.sale_amount[idx, 70:90].astype(np.float64)  # observable days: known demand
        a_groups = {k: v[idx] for k, v in groups.items()}
        a_info = {"n_series": int(len(idx)), "incidence_levels": {k: float(v) for k, v in levels_p.items()}, "history_days": list(REGIME_A_HISTORY)}
        eligible = np.zeros(obs.shape, bool)
        eligible[idx] = True
        for k_i, inten in enumerate(INTENSITIES):
            if inten == "NONE":
                mask = np.zeros(so.shape, bool)
            else:
                mask = lib.generate(eligible, np.arange(REGIME_A_HISTORY[0], REGIME_A_HISTORY[1] + 1), 3100 + k_i,
                                    incidence_override=float(levels_p[inten])) & ~so
            fa, hidden_hours, hidden_sales = regime_a_forecasts(cube, prof, method, idx, mask, models, None)
            a_info[inten] = {"artificial_stockout_hours": hidden_hours, "hidden_sales": hidden_sales, "seed": 3100 + k_i}
            for ratio in COST_RATIOS:
                for S in SHELF_LIVES:
                    for L in LEAD_TIMES:
                        res = run_pair(known, fa, 70, 89, ratio, S, L)
                        sid = f"A-internal-{inten}-R{ratio}-S{S}-L{L}"
                        meta = {"scenario_id": sid, "regime": "A", "window": "internal", "intensity": inten, "cost_ratio": ratio,
                                "critical_ratio": quantile_for_ratio(ratio), "shelf_life": S, "lead_time": L, "scored_days": "77-89"}
                        rows, per, seg = summarize(res, ratio, meta, a_groups if L == 1 else None)
                        scen_rows += rows
                        seg_rows += seg
                        if L == 1:
                            series_frames.append(pl.DataFrame({"store_id": cube.store_id[idx], "product_id": cube.product_id[idx], "scenario_id": sid, **per}))
            guard.check()
            print("Regime A", inten, "done", flush=True)

        # ------------------------------------------------ decision layer at the external decision origin (day 89), L = 1
        dec_frames, whatif = [], {}
        w0, w1 = WINDOWS["external"]
        for ratio in COST_RATIOS:
            q = quantile_for_ratio(ratio)
            for S in SHELF_LIVES:
                res = run_pair(d_eval[:, w0 : w1 + 1], fcs, w0, w1, ratio, S, 1)
                t_dec = 89 - w0
                frame = {**keys, "cost_ratio": np.full(cube.n, ratio), "critical_ratio": np.full(cube.n, q), "shelf_life": np.full(cube.n, S),
                         "lead_time": np.full(cube.n, 1), "decision_day": np.full(cube.n, 89)}
                for p in PIPELINES:
                    r = res[p]
                    tot = r.totals()
                    frame[f"on_hand_{p}"] = r.end_on_hand[:, t_dec]
                    frame[f"outstanding_{p}"] = np.zeros(cube.n)
                    frame[f"forecast_q50_{p}"] = fcs[p][qkey(0.5, 1)][:, 89]
                    frame[f"order_up_to_{p}"] = fcs[p][qkey(q, 1)][:, 89]
                    frame[f"recommended_order_{p}"] = r.orders[:, t_dec]
                    frame[f"sim_lost_{p}"] = tot["lost"]
                    frame[f"sim_spoilage_{p}"] = tot["spoilage"]
                    frame[f"sim_fill_rate_{p}"] = np.where(tot["demand"] > 0, tot["sales"] / np.maximum(tot["demand"], 1e-12), np.nan)
                    frame[f"sim_ntc_{p}"] = V.ntc(tot["lost"], tot["spoilage"], ratio)
                frame["material_order_change"] = material_change(frame["recommended_order_raw"], frame["recommended_order_recovered"])
                dec_frames.append(pl.DataFrame(frame))
            for p in PIPELINES:
                whatif[f"up_to_{p}_R{ratio}"] = fcs[p][qkey(q, 1)][:, w0 : w1 + 1]
        decisions = pl.concat(dec_frames)
        wi = {"store_id": np.repeat(cube.store_id, w1 - w0 + 1), "product_id": np.repeat(cube.product_id, w1 - w0 + 1),
              "day": np.tile(np.arange(w0, w1 + 1), cube.n), "demand_eval": d_eval[:, w0 : w1 + 1].ravel(),
              "demand_is_observed": obs[:, w0 : w1 + 1].ravel()}
        wi.update({k: v.ravel() for k, v in whatif.items()})

    scen = pl.DataFrame(scen_rows, infer_schema_length=None)
    scen.write_csv(OUT / "scenario_results.csv")
    pl.DataFrame(seg_rows, infer_schema_length=None).write_csv(OUT / "segment_results.csv")
    pl.concat(series_frames).write_parquet(OUT / "series_results_L1.parquet", compression="zstd", compression_level=19)
    decisions.write_parquet(OUT / "decisions.parquet", compression="zstd", compression_level=19)
    pl.DataFrame(wi).write_parquet(OUT / "whatif_inputs.parquet", compression="zstd", compression_level=19)
    report = {"version": VERSION, "recovery_method": sel, "cohort_id": cm["cohort_id"], "windows": WINDOWS, "burn_in": BURN_IN,
              "regime_a": a_info, "default_scenario": DEFAULT, "label": V.LABEL,
              "lead_time_0": "equivalent to L=1 under end-of-day ordering with next-morning arrival (D-022); not simulated separately",
              "runtime_seconds": round(time.perf_counter() - t0, 1), "resource_usage": guard.summary(),
              "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with open(OUT / "simulation_report.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, default=float) + "\n")
    register(ExperimentRecord(
        phase=7, stage="simulation_and_value", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=3100,
        config={"shelf_lives": SHELF_LIVES, "lead_times": LEAD_TIMES, "cost_ratios": COST_RATIOS, "windows": WINDOWS,
                "intensities": INTENSITIES, "regime_a_history": REGIME_A_HISTORY, "version": VERSION},
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cm["cohort_id"], cohort_hash=cm["cohort_hash"],
        recovery_model=sel, recovery_version="recovery-1.0", forecast_model="lightgbm_quantile_direct7", forecast_version="forecast-1.0",
        simulation_version=VERSION, scenario_id="grid", Co=1.0, provenance=prov,
        notes="Regime B (internal+external windows) and Regime A (known demand, 4 censoring intensities); decisions at day 89.",
    ))
    d = scen.filter((pl.col("pipeline") == "REV") & (pl.col("lead_time") == 1) & (pl.col("shelf_life") == 3))
    print(d.select("scenario_id", "rev", "rev_ci_low", "rev_ci_high", "share_decisions_material_order_change").to_pandas().to_string())
    print("runtime", report["runtime_seconds"], guard.summary())


if __name__ == "__main__":
    main()
