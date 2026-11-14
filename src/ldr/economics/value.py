"""Normalized business value (owner definition, methodology v2 §16).

Co = 1, Cu = Cu/Co ratio.

- Mismatch cost (the NTC numerator, sim-1.0 ``ntc``) = Cu·ΣLostSales + Co·ΣSpoilage over scored days.
- **Normalized Total Cost** (primary metric, final phase): NTC = mismatch cost / ΣDemand.
- **ΔNTC%** = (NTC_raw − NTC_rec) / NTC_raw × 100. Positive means the recovered-demand policy has
  the lower normalized cost. Raw and recovered face the same demand, so ΣDemand cancels and
  ΔNTC% = 100 × REV, where REV = (cost_raw − cost_rec) / max(|cost_raw|, 1e-6) is the sim-1.0 name.

These values are normalized, relative, counterfactual and scenario-based, never currency.
"""

from __future__ import annotations

import numpy as np

EPS = 1e-6
LABEL = "normalized, relative, counterfactual, scenario-based (not AED/USD)"


def ntc(lost, spoilage, cu: float, co: float = 1.0):
    return cu * np.asarray(lost, float) + co * np.asarray(spoilage, float)


def rev(ntc_raw, ntc_rec):
    ntc_raw, ntc_rec = np.asarray(ntc_raw, float), np.asarray(ntc_rec, float)
    return (ntc_raw - ntc_rec) / np.maximum(np.abs(ntc_raw), EPS)


def ntc_normalized(lost, spoilage, demand, cu: float, co: float = 1.0) -> float:
    """Pooled NTC = (Cu·ΣLost + Co·ΣSpoilage) / ΣDemand. A zero demand total gives NA, never 0."""
    d = float(np.sum(demand))
    return float((cu * np.sum(lost) + co * np.sum(spoilage)) / d) if d > 0 else float("nan")


def delta_ntc_pct(ntc_raw, ntc_rec):
    """ΔNTC% = (NTC_raw − NTC_rec) / NTC_raw × 100. NA where NTC_raw is 0 (no cost to reduce)."""
    ntc_raw, ntc_rec = np.asarray(ntc_raw, float), np.asarray(ntc_rec, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(ntc_raw > 0, 100.0 * (ntc_raw - ntc_rec) / np.where(ntc_raw > 0, ntc_raw, 1.0), np.nan)
    return float(out) if out.ndim == 0 else out


def ci_verdict(lo: float, hi: float) -> str:
    """Interpretation rule for a 95% CI of ΔNTC% (confidence intervals are primary, not p-values)."""
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return "unavailable"
    if lo > 0:
        return "recovered lower cost"
    if hi < 0:
        return "recovered higher cost"
    return "no clear difference"


def _na(num, den):
    num, den = np.asarray(num, float), np.asarray(den, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)


def operational(tot: dict) -> dict:
    """Owner metric definitions. A zero denominator gives NA, never 0."""
    return {
        "lost_sales": tot["lost"], "fill_rate": _na(tot["sales"], tot["demand"]),
        "lost_sales_rate": _na(tot["lost"], tot["demand"]), "spoilage_rate": _na(tot["spoilage"], tot["received"]),
        "spoilage_per_demand": _na(tot["spoilage"], tot["demand"]),  # demand-denominator variant (enters NTC)
        "inventory_exposure": tot["exposure_mean_on_hand"],
    }


def pooled(tot: dict) -> dict:
    """Portfolio metrics: sums pooled over series (D-019b)."""
    s = {k: float(np.sum(v)) for k, v in tot.items() if k != "exposure_mean_on_hand"}
    s["exposure_mean_on_hand"] = float(np.mean(tot["exposure_mean_on_hand"]))
    op = {k: (float(v) if np.ndim(v) == 0 else v) for k, v in operational(s).items()}
    return {**s, **op}


def bootstrap_rev(lost_raw, spoil_raw, lost_rec, spoil_rec, cu: float, n_boot: int = 1000, seed: int = 7000) -> dict:
    """Paired series-level bootstrap 95% CI for the portfolio REV."""
    rng = np.random.default_rng(seed)
    a = ntc(lost_raw, spoil_raw, cu)
    b = ntc(lost_rec, spoil_rec, cu)
    n = len(a)
    w = rng.multinomial(n, np.full(n, 1 / n), size=n_boot)  # (B, n) resample counts
    ra, rb = w @ a, w @ b
    vals = (ra - rb) / np.maximum(np.abs(ra), EPS)
    point = float(rev(a.sum(), b.sum()))
    lo, hi = np.quantile(vals, [0.025, 0.975])
    return {"rev": point, "ci95": [float(lo), float(hi)], "n_series": int(n), "share_series_rev_positive": float((rev(a, b) > 0).mean())}


def bootstrap_delta_ntc(lost_raw, spoil_raw, lost_rec, spoil_rec, demand, cu: float, co: float = 1.0,
                        n_boot: int = 1000, seed: int = 7000) -> dict:
    """Paired bootstrap 95% CI for the pooled ΔNTC%, resampling store-SKU series (never days).

    Each replicate draws the series with replacement. A drawn series brings its raw outcome, its
    recovered outcome and its demand together, so the raw/recovered pairing is never broken. The
    pooled NTC of each policy and ΔNTC% are then recomputed from the resampled series.
    """
    lost_raw, spoil_raw, lost_rec, spoil_rec, demand = (np.asarray(a, float) for a in (lost_raw, spoil_raw, lost_rec, spoil_rec, demand))
    n = len(demand)
    if not (len(lost_raw) == len(spoil_raw) == len(lost_rec) == len(spoil_rec) == n):
        raise ValueError("raw and recovered outcomes must be paired series by series")
    cost_raw, cost_rec = ntc(lost_raw, spoil_raw, cu, co), ntc(lost_rec, spoil_rec, cu, co)
    rng = np.random.default_rng(seed)
    w = rng.multinomial(n, np.full(n, 1 / n), size=n_boot)  # (B, n): how often each series is drawn
    d = w @ demand
    with np.errstate(divide="ignore", invalid="ignore"):
        ntc_raw_b, ntc_rec_b = (w @ cost_raw) / d, (w @ cost_rec) / d
    vals = delta_ntc_pct(ntc_raw_b, ntc_rec_b)
    vals = vals[np.isfinite(vals)]
    lo, hi = (float(x) for x in np.quantile(vals, [0.025, 0.975])) if len(vals) else (float("nan"), float("nan"))
    ntc_raw = ntc_normalized(lost_raw, spoil_raw, demand, cu, co)
    ntc_rec = ntc_normalized(lost_rec, spoil_rec, demand, cu, co)
    return {"ntc_raw": ntc_raw, "ntc_recovered": ntc_rec, "delta_ntc_pct": float(delta_ntc_pct(ntc_raw, ntc_rec)), "ci95": [lo, hi],
            "verdict": ci_verdict(lo, hi), "n_series": int(n), "n_boot": int(n_boot), "n_boot_valid": int(len(vals)), "seed": int(seed),
            "share_series_lower_cost_recovered": float((cost_rec < cost_raw).mean()),
            "share_series_higher_cost_recovered": float((cost_rec > cost_raw).mean())}


def order_divergence(orders_raw, orders_rec) -> dict:
    """How much the two policies' daily orders differ (scored decisions, same days and series)."""
    from ldr.forecasting.divergence import material_change

    a, b = np.asarray(orders_raw, float), np.asarray(orders_rec, float)
    if a.shape != b.shape:
        raise ValueError("raw and recovered orders must cover the same series and days")
    tot = float(a.sum())
    return {"share_material_order_change": float(material_change(a, b).mean()),
            "mean_abs_order_diff": float(np.abs(b - a).mean()),
            "mean_order_raw": float(a.mean()), "mean_order_recovered": float(b.mean()),
            "rel_total_order_diff": float((b.sum() - tot) / tot) if tot > 0 else float("nan"),
            "share_orders_higher_recovered": float((b > a + 1e-12).mean()),
            "share_orders_lower_recovered": float((b < a - 1e-12).mean())}
