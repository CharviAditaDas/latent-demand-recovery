"""Normalized business value (owner definition, methodology v2 §16).

Co = 1, Cu = Cu/Co ratio. NTC = Cu·ΣLostSales + Co·ΣSpoilage over scored days.
REV = (NTC_raw − NTC_rec) / max(|NTC_raw|, 1e-6): REV > 0 means the recovered policy has the
lower normalized counterfactual cost. These values are normalized, relative, counterfactual and
scenario-based, never currency.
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


def _na(num, den):
    num, den = np.asarray(num, float), np.asarray(den, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)


def operational(tot: dict) -> dict:
    """Owner metric definitions. A zero denominator gives NA, never 0."""
    return {
        "lost_sales": tot["lost"], "fill_rate": _na(tot["sales"], tot["demand"]),
        "lost_sales_rate": _na(tot["lost"], tot["demand"]), "spoilage_rate": _na(tot["spoilage"], tot["received"]),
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
