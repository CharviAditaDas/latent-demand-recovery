"""Final phase, steps 2–4: rolling Newsvendor ordering, perishable simulation (Regimes A and B), business value.

Usage:  python scripts/run_simulation.py          (after scripts/run_quantile_extension.py)

sim-1.1 (D-032…D-036). Compared with sim-1.0 only the following changed:
- the order-up-to level is the direct forecast at the *exact* critical ratio (Q20, Q33.3, Q50,
  Q66.7, Q80; forecast-1.1), with the frozen median reused for Cu/Co = 1;
- the primary metric is the demand-normalized NTC and ΔNTC% with a paired series bootstrap CI;
- order divergence, the demand-denominator spoilage rate and daily ordering/inventory artifacts
  are reported.
The simulator dynamics, windows, burn-in, regimes, seeds and bootstrap settings are unchanged.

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
from ldr.forecasting.models import (  # noqa: E402
    CR_QUANTILES,
    DISPLAY_QUANTILES,
    NV_LABEL,
    NV_LEVELS,
    NV_QUANTILES,
    decision_set,
    isotonic_rows,
)
from ldr.inventory.policy import (  # noqa: E402
    COST_RATIOS,
    critical_ratio,
    quantile_for_ratio,
    quantile_key,
    quantile_name,
)
from ldr.recovery import features as F  # noqa: E402
from ldr.recovery.checkpoints import load_method  # noqa: E402
from ldr.recovery.engine import recover_natural  # noqa: E402
from ldr.recovery.masking import EpisodeLibrary  # noqa: E402
from ldr.simulation.outputs import daily_portfolio, daily_trajectories  # noqa: E402
from ldr.simulation.simulator import BURN_IN, VERSION, simulate  # noqa: E402
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT  # noqa: E402

OUT = ARTIFACTS_DIR / "simulation"
SHELF_LIVES = (1, 3, 5, 7)
PRIMARY_LEAD_TIME = 1  # frozen specification
LEAD_TIMES = (1, 2)  # L = 2 is the pre-existing owner sensitivity (D-029); it is outside the primary 40-cell grid
WINDOWS = {"internal": (70, 89), "external": (83, 96)}
PIPELINES = ("raw", "recovered")
REGIME_A_HISTORY = (42, 88)
INTENSITIES = ("NONE", "LOW", "MEDIUM", "HIGH")
DEFAULT = {"cost_ratio": 1.0, "shelf_life": 3, "lead_time": 1}
N_BOOT, BOOT_SEED = 1000, 7000  # predefined (D-005, D-019b)
REFERENCE = {"window": "external", "shelf_life": 3}  # committed per-series daily trajectories (all five cost ratios)
LABELS = tuple(NV_LABEL[q] for q in NV_LEVELS)
TOL = 1e-9


def qkey(q, h):
    return f"q{q:.4f}_h{h}"


def policy_inputs(nv: dict, w0: int, w1: int, ratio: float, L: int) -> dict:
    """Order-up-to arrays indexed by window-local day (decision at the end of that day).

    Column t holds the forecast made at origin day w0 + t, i.e. with information through that day
    only: the h = 1 quantile at the critical ratio (and, for L = 2, the h = 2 quantile and the median).
    """
    days = np.arange(w0, w1 + 1)
    k = quantile_key(ratio)
    up1 = nv[f"{k}_h1"][:, days]
    if L == 1:
        return {"up_to_next": up1}
    return {"up_to_next": up1, "up_to_next2": nv[f"{k}_h2"][:, days], "median_next": nv["q50_h1"][:, days]}


def run_pair(demand, fcs, w0, w1, ratio, S, L):
    """Simulate raw and recovered policies on the same demand. Returns {pipeline: SimResult}."""
    res = {p: simulate(demand, shelf_life=S, lead_time=L, **policy_inputs(fcs[p], w0, w1, ratio, L)) for p in PIPELINES}
    check_pair(res, L)
    return res


def check_pair(res: dict, L: int) -> None:
    """Hard validity checks on every simulated cell (a failure invalidates the run)."""
    a, b = res["raw"], res["recovered"]
    assert np.array_equal(a.demand, b.demand), "raw and recovered must face identical realized demand"
    for r in (a, b):
        assert (r.orders >= 0).all() and (r.lost >= -TOL).all() and (r.spoilage >= -TOL).all(), "negative order / lost sales / spoilage"
        assert np.allclose(r.received[:, L:], r.orders[:, :-L]) and (r.received[:, :L] == 0).all(), "lead time violated"
        assert (r.orders[:, -1] == 0).all(), "an order was placed after the last simulated day"
        assert r.burn_in == BURN_IN and (r.sales <= r.demand + TOL).all()


def summarize(res: dict, ratio: float, meta: dict, groups: dict | None = None) -> tuple[list, dict, list, dict]:
    """Pooled scenario rows (one per pipeline, plus the paired comparison), per-series and segment rows."""
    tot = {p: res[p].totals() for p in PIPELINES}
    cost = {p: V.ntc(tot[p]["lost"], tot[p]["spoilage"], ratio) for p in PIPELINES}
    demand = tot["raw"]["demand"]
    assert float(demand.sum()) > 0, "NTC denominator (ΣDemand) is zero"
    n_series, n_days = res["raw"].demand.shape[0], res["raw"].demand.shape[1] - BURN_IN
    rows = []
    for p in PIPELINES:
        pooled = V.pooled(tot[p])
        assert 0 <= pooled["fill_rate"] <= 1 + TOL
        rows.append({**meta, "pipeline": p, "n_series": n_series, "ntc": float(cost[p].sum()),
                     "ntc_normalized": V.ntc_normalized(tot[p]["lost"], tot[p]["spoilage"], demand, ratio),
                     **{k: pooled[k] for k in ("demand", "sales", "lost", "spoilage", "received", "fill_rate", "lost_sales_rate", "spoilage_rate",
                                               "spoilage_per_demand", "exposure_mean_on_hand", "orders")},
                     "mean_daily_order": pooled["orders"] / (n_series * n_days)})
    b = V.bootstrap_delta_ntc(tot["raw"]["lost"], tot["raw"]["spoilage"], tot["recovered"]["lost"], tot["recovered"]["spoilage"], demand, ratio,
                              n_boot=N_BOOT, seed=BOOT_SEED)
    rev = float(V.rev(cost["raw"].sum(), cost["recovered"].sum()))
    assert abs(b["delta_ntc_pct"] - 100 * rev) < 1e-6, "ΔNTC% must equal 100 × REV (identical demand)"
    od = V.order_divergence(res["raw"].scored(res["raw"].orders), res["recovered"].scored(res["recovered"].orders))
    raw_row, rec_row = rows[0], rows[1]
    cmp_row = {**meta, "pipeline": "REV", "n_series": n_series, "rev": rev, "rev_ci_low": b["ci95"][0] / 100, "rev_ci_high": b["ci95"][1] / 100,
               "delta_ntc_pct": b["delta_ntc_pct"], "delta_ntc_pct_ci_low": b["ci95"][0], "delta_ntc_pct_ci_high": b["ci95"][1], "verdict": b["verdict"],
               "n_boot": b["n_boot"], "share_series_rev_positive": b["share_series_lower_cost_recovered"],
               "share_decisions_material_order_change": od["share_material_order_change"], "mean_abs_order_diff": od["mean_abs_order_diff"],
               "rel_total_order_diff": od["rel_total_order_diff"], "share_orders_higher_recovered": od["share_orders_higher_recovered"],
               "share_orders_lower_recovered": od["share_orders_lower_recovered"],
               "delta_lost": float(tot["recovered"]["lost"].sum() - tot["raw"]["lost"].sum()),
               "delta_spoilage": float(tot["recovered"]["spoilage"].sum() - tot["raw"]["spoilage"].sum())}
    rows.append(cmp_row)
    grid_row = {**meta, "quantile": quantile_name(ratio), "n_series": n_series, "scored_days_per_series": n_days, "demand": raw_row["demand"],
                "ntc_raw": raw_row["ntc_normalized"], "ntc_recovered": rec_row["ntc_normalized"], "delta_ntc_pct": b["delta_ntc_pct"],
                "ci95_low": b["ci95"][0], "ci95_high": b["ci95"][1], "verdict": b["verdict"],
                **{f"{k}_{p}": r[k] for k in ("lost_sales_rate", "fill_rate", "spoilage_rate", "spoilage_per_demand", "exposure_mean_on_hand", "mean_daily_order")
                   for p, r in (("raw", raw_row), ("recovered", rec_row))},
                "lost_raw": raw_row["lost"], "lost_recovered": rec_row["lost"], "spoilage_raw": raw_row["spoilage"], "spoilage_recovered": rec_row["spoilage"],
                "share_material_order_change": od["share_material_order_change"], "mean_abs_order_diff": od["mean_abs_order_diff"],
                "rel_total_order_diff": od["rel_total_order_diff"], "share_series_lower_cost_recovered": b["share_series_lower_cost_recovered"],
                "share_series_higher_cost_recovered": b["share_series_higher_cost_recovered"], "n_boot": b["n_boot"], "bootstrap_seed": b["seed"]}
    per_series = {"ntc_raw": cost["raw"], "ntc_recovered": cost["recovered"],
                  **{f"{k}_{p}": tot[p][k] for p in PIPELINES for k in ("lost", "spoilage", "sales", "demand", "received", "exposure_mean_on_hand", "orders")}}
    seg_rows = []
    if groups:
        for gname, labels in groups.items():
            for g in np.unique(labels):
                m = labels == g
                seg_rows.append({**meta, "segment_type": gname, "segment": str(g), "n_series": int(m.sum()),
                                 "ntc_raw": float(cost["raw"][m].sum()), "ntc_recovered": float(cost["recovered"][m].sum()),
                                 "rev": float(V.rev(cost["raw"][m].sum(), cost["recovered"][m].sum())),
                                 "fill_rate_raw": float(tot["raw"]["sales"][m].sum() / max(tot["raw"]["demand"][m].sum(), 1e-12)),
                                 "fill_rate_recovered": float(tot["recovered"]["sales"][m].sum() / max(tot["recovered"]["demand"][m].sum(), 1e-12)),
                                 "spoilage_rate_raw": float(tot["raw"]["spoilage"][m].sum() / max(tot["raw"]["received"][m].sum(), 1e-12)),
                                 "spoilage_rate_recovered": float(tot["recovered"]["spoilage"][m].sum() / max(tot["recovered"]["received"][m].sum(), 1e-12))})
    return rows, per_series, seg_rows, grid_row


def regime_a_forecasts(cube, prof, method, idx, mask, models, nv_models):
    """Re-forecast Regime A series from an artificially censored history using the frozen final models.

    The median follows the frozen forecast-1.0 procedure. The four exact decision quantiles come
    from the forecast-1.1 models and are made non-crossing around that median (D-033).
    """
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

            def predict(model, X=X, og=og):
                pred = np.full((len(idx), 97), np.nan, np.float32)
                pred[:, og] = model.predict(X, num_threads=3).reshape(len(og), len(idx)).T
                return pred

            st = np.stack([predict(models[(p, q, h)]) for q in levels], -1)  # frozen forecast-1.0 procedure
            flat = st.reshape(-1, len(levels))
            ok = ~np.isnan(flat).any(1)
            flat[ok] = isotonic_rows(flat[ok])
            q50 = np.maximum(flat.reshape(st.shape), 0)[..., levels.index(0.50)]
            raw = {NV_LABEL[q]: predict(nv_models[(p, q, h)]) for q in NV_QUANTILES}
            for lab, a in zip(LABELS, decision_set(raw["q20"], raw["q33"], q50, raw["q67"], raw["q80"])):
                out[f"{lab}_h{h}"] = a.astype(np.float32)
        fcs[p] = out
    return fcs, float(m.sum()), float(lost_sales.sum())


def main() -> None:
    import lightgbm as lgb

    prov = provenance()
    t0 = time.perf_counter()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    cm = json.loads((ARTIFACTS_DIR / "cohort" / "cohort_manifest.json").read_text(encoding="utf-8"))
    sel = json.loads((ARTIFACTS_DIR / "recovery" / "selection.json").read_text(encoding="utf-8"))["selected_method"]
    qrep = json.loads((ARTIFACTS_DIR / "forecast" / "quantile_extension_report.json").read_text(encoding="utf-8"))
    cube = load_cohort_cube()
    assert cube.n == cm["n_series"] == 5000, "the frozen 5,000-series cohort is required"
    y, so = F.window(cube)
    obs = ~so.any(2)
    rec = np.load(work_dir() / f"recovered_daily_{sel}.npy").astype(np.float64)
    d_eval = np.where(obs, cube.sale_amount, rec)  # Regime B reconstructed-demand trajectory (not ground truth)
    frozen = {p: dict(np.load(work_dir() / f"forecasts_{p}.npz")) for p in PIPELINES}
    fcs = {p: dict(np.load(work_dir() / f"forecasts_nv_{p}.npz")) for p in PIPELINES}
    for p in PIPELINES:  # the median used for Cu/Co = 1 is the frozen Phase 3 forecast, not a refit
        assert np.array_equal(fcs[p]["q50_h1"], frozen[p][qkey(0.50, 1)], equal_nan=True), "Q50 is not the frozen forecast-1.0 median"
    mapping = [{"cost_ratio": r, "critical_ratio": critical_ratio(r), "forecast_quantile": quantile_for_ratio(r), "quantile": quantile_name(r),
                "array_key": quantile_key(r)} for r in COST_RATIOS]
    assert all(abs(m["critical_ratio"] - m["forecast_quantile"]) < 1e-12 for m in mapping)
    series_conf = pl.read_csv(ARTIFACTS_DIR / "recovery" / "series_recovery.csv").sort("store_id", "product_id")
    groups = {"volume_tier": cube.volume_tier, "stockout_tier": cube.stockout_tier,
              "category": cube.first_category_id.astype(str), "recovery_confidence": series_conf["recovery_confidence"].to_numpy()}
    OUT.mkdir(parents=True, exist_ok=True)
    scen_rows, seg_rows, series_frames, grid_rows, daily_rows = [], [], [], [], []
    ref_traj = []
    keys = {"store_id": cube.store_id, "product_id": cube.product_id}

    with ResourceGuard(max_ram_gb=12) as guard:
        # ------------------------------------------------ Regime B (main natural-stockout experiment)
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
                        rows, per, seg, grid = summarize(res, ratio, meta, groups if L == 1 else None)
                        scen_rows += rows
                        seg_rows += seg
                        grid_rows.append(grid)
                        daily_rows += daily_portfolio(res, sid, w0)
                        if L == PRIMARY_LEAD_TIME:
                            series_frames.append(pl.DataFrame({**keys, "scenario_id": sid, **per}))
                            if wname == REFERENCE["window"] and S == REFERENCE["shelf_life"]:
                                ref_traj.append(daily_trajectories(res, keys, w0, ratio, S, sid))
            guard.check()
        print("Regime B done", round(time.perf_counter() - t0, 1), "s", flush=True)

        # ------------------------------------------------ Regime A (known demand, artificial censoring of history)
        idx = np.flatnonzero(obs[:, 70:90].all(1))
        lib = EpisodeLibrary.build(cube)
        incidence = so[:, :70].any(2).mean(1)
        levels_p = dict(zip(("LOW", "MEDIUM", "HIGH"), np.quantile(incidence, [0.25, 0.5, 0.75])))
        method = load_method(sel)
        prof = F.fit_profiles(cube)
        lv = sorted(set(DISPLAY_QUANTILES) | set(CR_QUANTILES))
        mdir = work_dir() / "models"
        models = {(p, q, h): lgb.Booster(model_file=str(mdir / f"final_{p}_{qkey(q, h)}.txt")) for p in PIPELINES for q in lv for h in (1, 2)}
        nv_models = {(p, q, h): lgb.Booster(model_file=str(mdir / f"nv_final_{p}_{NV_LABEL[q]}_h{h}.txt")) for p in PIPELINES for q in NV_QUANTILES for h in (1, 2)}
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
            fa, hidden_hours, hidden_sales = regime_a_forecasts(cube, prof, method, idx, mask, models, nv_models)
            a_info[inten] = {"artificial_stockout_hours": hidden_hours, "hidden_sales": hidden_sales, "seed": 3100 + k_i}
            if inten == "NONE":  # without artificial censoring the re-forecast must equal the Regime B forecasts
                dev = max(float(np.nanmax(np.abs(fa[p][f"{lab}_h1"][:, 69:89] - fcs[p][f"{lab}_h1"][idx, 69:89]))) for p in PIPELINES for lab in LABELS)
                assert dev < 1e-5, f"Regime A (NONE) forecasts differ from the frozen forecasts by {dev}"
                a_info["none_matches_regime_b_forecasts_max_abs_diff"] = dev
            for ratio in COST_RATIOS:
                for S in SHELF_LIVES:
                    for L in LEAD_TIMES:
                        res = run_pair(known, fa, 70, 89, ratio, S, L)
                        sid = f"A-internal-{inten}-R{ratio}-S{S}-L{L}"
                        meta = {"scenario_id": sid, "regime": "A", "window": "internal", "intensity": inten, "cost_ratio": ratio,
                                "critical_ratio": quantile_for_ratio(ratio), "shelf_life": S, "lead_time": L, "scored_days": "77-89"}
                        rows, per, seg, grid = summarize(res, ratio, meta, a_groups if L == 1 else None)
                        scen_rows += rows
                        seg_rows += seg
                        grid_rows.append(grid)
                        daily_rows += daily_portfolio(res, sid, 70)
                        if L == PRIMARY_LEAD_TIME:
                            series_frames.append(pl.DataFrame({"store_id": cube.store_id[idx], "product_id": cube.product_id[idx], "scenario_id": sid, **per}))
            guard.check()
            print("Regime A", inten, "done", flush=True)

        # ------------------------------------------------ decision layer at the external decision origin (day 89), L = 1
        dec_frames, whatif = [], {}
        w0, w1 = WINDOWS["external"]
        for ratio in COST_RATIOS:
            q, k = quantile_for_ratio(ratio), quantile_key(ratio)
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
                    frame[f"forecast_q50_{p}"] = fcs[p]["q50_h1"][:, 89]
                    frame[f"order_up_to_{p}"] = fcs[p][f"{k}_h1"][:, 89]
                    frame[f"recommended_order_{p}"] = r.orders[:, t_dec]
                    frame[f"sim_lost_{p}"] = tot["lost"]
                    frame[f"sim_spoilage_{p}"] = tot["spoilage"]
                    frame[f"sim_fill_rate_{p}"] = np.where(tot["demand"] > 0, tot["sales"] / np.maximum(tot["demand"], 1e-12), np.nan)
                    frame[f"sim_ntc_{p}"] = V.ntc(tot["lost"], tot["spoilage"], ratio)
                frame["material_order_change"] = material_change(frame["recommended_order_raw"], frame["recommended_order_recovered"])
                dec_frames.append(pl.DataFrame(frame))
        decisions = pl.concat(dec_frames)
        # daily policy inputs for every decision day of both windows (days 70-96): the complete, loss-free
        # basis of every daily order (the order-up-to level does not depend on the shelf life)
        d0, d1 = WINDOWS["internal"][0], WINDOWS["external"][1]
        nd = d1 - d0 + 1
        for ratio in COST_RATIOS:
            for p in PIPELINES:
                whatif[f"up_to_{p}_R{ratio}"] = fcs[p][f"{quantile_key(ratio)}_h1"][:, d0 : d1 + 1]
        wi = {"store_id": np.repeat(cube.store_id, nd), "product_id": np.repeat(cube.product_id, nd),
              "day": np.tile(np.arange(d0, d1 + 1), cube.n), "demand_eval": d_eval[:, d0 : d1 + 1].ravel(),
              "demand_is_observed": obs[:, d0 : d1 + 1].ravel()}
        wi.update({k: v.ravel() for k, v in whatif.items()})

    scen = pl.DataFrame(scen_rows, infer_schema_length=None)
    scen.write_csv(OUT / "scenario_results.csv")
    grid = pl.DataFrame(grid_rows, infer_schema_length=None)
    grid.write_csv(OUT / "business_value_grid.csv")
    pl.DataFrame(daily_rows).write_csv(OUT / "daily_portfolio.csv")
    pl.DataFrame(seg_rows, infer_schema_length=None).write_csv(OUT / "segment_results.csv")
    pl.concat(series_frames).write_parquet(OUT / "series_results_L1.parquet", compression="zstd", compression_level=19)
    decisions.write_parquet(OUT / "decisions.parquet", compression="zstd", compression_level=19)
    pl.DataFrame(wi).write_parquet(OUT / "whatif_inputs.parquet", compression="zstd", compression_level=19)
    ref = pl.concat(ref_traj)
    ref.write_parquet(OUT / "daily_orders_reference.parquet", compression="zstd", compression_level=19)

    primary = grid.filter(pl.col("lead_time") == PRIMARY_LEAD_TIME)
    verdicts = {f"{r}-{w}-{i}": dict(zip(*np.unique(g["verdict"].to_numpy(), return_counts=True)))
                for (r, w, i), g in primary.group_by(["regime", "window", "intensity"], maintain_order=True)}
    report = {"version": VERSION, "forecast_version": qrep["version"], "forecast_experiment_id": qrep["experiment_id"], "recovery_method": sel,
              "cohort_id": cm["cohort_id"], "n_series": cube.n, "windows": WINDOWS, "burn_in": BURN_IN,
              "cost_ratio_mapping": mapping, "shelf_lives": list(SHELF_LIVES), "primary_lead_time": PRIMARY_LEAD_TIME,
              "lead_time_sensitivity": "L = 2 is the pre-existing owner sensitivity (D-029); it is outside the frozen primary 40-cell grid",
              "issuing": "FEFO", "initial_state": "zero on-hand, zero outstanding",
              "policy": "rolling daily order-up-to: Q_t = max(0, S_t − IP_t), S_t = h=1 forecast quantile at the critical ratio from origin t",
              "regime_b": {"demand": "observed sales on observable days, frozen recovered demand otherwise (identical for both policies)",
                           "n_series": cube.n, "cells_per_window": len(COST_RATIOS) * len(SHELF_LIVES)},
              "regime_a": a_info,
              "bootstrap": {"unit": "store-SKU series (paired raw/recovered)", "n_boot": N_BOOT, "seed": BOOT_SEED, "ci": "percentile 95%"},
              "ntc_definition": "NTC = (Cu·ΣLostSales + Co·ΣSpoilage) / ΣDemand over scored days, pooled over series; ΔNTC% = (NTC_raw − NTC_rec)/NTC_raw × 100",
              "verdict_counts_primary_grid": {k: {kk: int(vv) for kk, vv in v.items()} for k, v in verdicts.items()},
              "checks": {"identical_demand_for_both_policies": True, "orders_non_negative": True, "lead_time_respected": True,
                         "q50_is_frozen_forecast_1_0_median": True, "fill_rate_in_unit_interval": True, "ntc_denominator_positive": True,
                         "delta_ntc_pct_equals_100_rev": True, "simulator_invariants": True,
                         "note": "each check is a hard assertion evaluated on every simulated cell; the run aborts on a failure"},
              "default_scenario": DEFAULT, "label": V.LABEL,
              "daily_artifacts": {
                  "whatif_inputs.parquet": "realized demand and the order-up-to level of every decision day (days 70-96), every series, cost ratio and pipeline",
                  "daily_orders_reference.parquet": f"every daily order and inventory state, Regime B {REFERENCE['window']} window, S = {REFERENCE['shelf_life']}, "
                                                    f"five cost ratios, both policies ({ref.height} rows)",
                  "daily_portfolio.csv": "portfolio totals per day, pipeline and scenario (all regimes and cells)",
                  "all_other_cells": "regenerated exactly from whatif_inputs.parquet by scripts/export_daily_trajectories.py (about 73 MB for the full grid; not committed)"},
              "lead_time_0": "equivalent to L=1 under end-of-day ordering with next-morning arrival (D-022); not simulated separately",
              "runtime_seconds": round(time.perf_counter() - t0, 1), "resource_usage": guard.summary(),
              "code_commit": prov["commit"] + ("" if prov["clean"] else "+dirty"),
              "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    rec = ExperimentRecord(
        phase=7, stage="simulation_and_value", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=3100,
        config={"shelf_lives": SHELF_LIVES, "lead_times": LEAD_TIMES, "cost_ratios": COST_RATIOS, "quantiles": [m["forecast_quantile"] for m in mapping],
                "windows": WINDOWS, "intensities": INTENSITIES, "regime_a_history": REGIME_A_HISTORY, "burn_in": BURN_IN,
                "n_boot": N_BOOT, "bootstrap_seed": BOOT_SEED, "version": VERSION, "forecast_version": qrep["version"]},
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cm["cohort_id"], cohort_hash=cm["cohort_hash"],
        recovery_model=sel, recovery_version="recovery-1.0", forecast_model="lightgbm_quantile_direct7", forecast_version=qrep["version"],
        simulation_version=VERSION, scenario_id="grid", Co=1.0, provenance=prov,
        notes="Final phase: exact critical-ratio quantiles (forecast-1.1), rolling daily Newsvendor, FEFO; Regime B (internal+external) and "
              "Regime A (known demand, 4 censoring intensities); normalized NTC, ΔNTC%, paired series bootstrap.",
    )
    report["experiment_id"] = rec.experiment_id
    with open(OUT / "simulation_report.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(report, indent=2, default=float) + "\n")
    register(rec)
    d = primary.filter(pl.col("shelf_life") == 3)
    print(d.select("scenario_id", "ntc_raw", "ntc_recovered", "delta_ntc_pct", "ci95_low", "ci95_high", "verdict").to_pandas().round(4).to_string())
    print("experiment", rec.experiment_id, "clean" if prov["clean"] else "DIRTY", "runtime", report["runtime_seconds"], guard.summary())


if __name__ == "__main__":
    main()
