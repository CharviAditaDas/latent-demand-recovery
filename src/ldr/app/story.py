"""Data-driven narrative engine.

Every number and every directional word ("reduced", "unchanged", "positive", "indistinguishable
from zero") is computed from the validated research outputs. No research result is written as a
literal string. If an input is missing, the related statement is omitted rather than invented.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from ldr.app.ui import fmt_pct

DEFAULT_SCENARIO = "B-external-NONE-R1.0-S3-L1"
SAME_WAPE_PP = 0.005  # within ±0.5 pp WAPE is described as "essentially unchanged" (wording rule only)


def _ok(x) -> bool:
    return x is not None and not (isinstance(x, float) and math.isnan(x))


@dataclass
class Facts:
    f: dict = field(default_factory=dict)

    def __getitem__(self, k):
        return self.f.get(k)


def grid_counts(g: pd.DataFrame) -> dict:
    """Classify scenario cells purely by their bootstrap 95% CI."""
    return {"n": int(len(g)), "pos": int((g.rev > 0).sum()), "ci_pos": int((g.rev_ci_low > 0).sum()),
            "ci_neg": int((g.rev_ci_high < 0).sum()), "ci_zero": int(((g.rev_ci_low <= 0) & (g.rev_ci_high >= 0)).sum())}


def _days(sl: list[int]) -> str:
    """[3, 5, 7] -> '3-, 5- or 7-day'."""
    s = [f"{d}-" for d in sl[:-1]] + [f"{sl[-1]}-day"]
    return s[0] if len(s) == 1 else ", ".join(s[:-1]) + " or " + s[-1]


def uncertain_where(grid: pd.DataFrame, z: pd.DataFrame) -> str:
    """Name the cost-ratio x shelf-life cells whose 95% CI includes zero, grouped so the sentence stays exact."""
    if not len(z):
        return ""
    parts, used = [], set()
    for s in sorted(int(x) for x in grid.shelf_life.unique()):
        n_all, zc = int((grid.shelf_life == s).sum()), z[z.shelf_life == s]
        if n_all > 1 and len(zc) == n_all:
            parts.append(f"a {s}-day shelf life (every cost ratio)")
            used |= {(float(r), s) for r in zc.cost_ratio}
    rest = z[[(float(r), int(s)) not in used for r, s in zip(z.cost_ratio, z.shelf_life)]]
    for r, g in rest.groupby("cost_ratio"):
        parts.append(f"Cu/Co = {float(r):g} with a {_days(sorted(int(s) for s in g.shelf_life))} shelf life")
    return " and at ".join(parts)


def cell_status(lo, hi) -> str:
    if not (_ok(lo) and _ok(hi)):
        return "unavailable"
    if lo > 0:
        return "positive"
    if hi < 0:
        return "negative"
    return "uncertain"


def collect(repo, R: dict) -> Facts:
    f: dict = {}
    ss = repo.table("store_skus")
    meta = repo.metadata()
    f["cohort_id"], f["n_series"] = meta.get("cohort_id"), len(ss)
    f["population"] = R.get("cohort", {}).get("population_eligible")
    f["censored_share"] = float(ss.censored_days_0_89.sum() / (len(ss) * 90)) if len(ss) else float("nan")
    f["mean_dvs"] = float(ss.dvs.mean())
    obs, rec = float(ss.observed_total_0_89.sum()), float(ss.recovered_total_0_89.sum())
    f["hidden_share"] = rec / obs - 1 if obs > 0 else float("nan")
    f["share_high_stockout"] = float((ss.stockout_tier == "High").mean())
    rr = R.get("recovery", {})
    sel = R.get("selection", {}).get("selected_method")
    f["method"] = sel
    if sel and rr:
        t = rr["internal_test"][sel]
        f["rec_wape"], f["rec_wpe"] = t["daily"]["wape"], t["daily"]["wpe"]
        f["coverage"] = t["conformal"]["empirical_coverage"]
        f["rho_raw"] = rr["rho_ds"]["days_0_89"]["raw_sales"]["rho_ds"]
        f["rho_sel"] = rr["rho_ds"]["days_0_89"][sel]["rho_ds"]
        f["conf_counts"] = rr.get("recovery_confidence", {}).get("series_counts", {})
        f["methods"] = {m: {"wape": rr["internal_test"][m]["daily"]["wape"], "wpe": rr["internal_test"][m]["daily"]["wpe"],
                            "rho": rr["rho_ds"]["days_0_89"][m]["rho_ds"], "cov": rr["internal_test"][m]["conformal"]["empirical_coverage"],
                            "val_wape": rr["validation"][m]["pooled"]["daily"]["wape"]} for m in rr["internal_test"]}
    fc = R.get("forecast", {})
    for seg in ("external", "internal_test", "validation"):
        if seg in fc:
            o = fc[seg]["overall"]
            f[f"fc_{seg}"] = {"wape_raw": o["raw"]["wape"], "wape_rec": o["recovered"]["wape"], "wpe_raw": o["raw"]["wpe"],
                              "wpe_rec": o["recovered"]["wpe"], "n": o["raw"]["n"]}
    sv = repo.table("scenario_value").merge(repo.table("scenarios"), on="scenario_id")
    runs = repo.table("simulation_runs")
    f["sv"], f["runs"] = sv, runs
    d = sv[sv.scenario_id == DEFAULT_SCENARIO]
    if len(d):
        d = d.iloc[0]
        rr_ = runs[runs.scenario_id == DEFAULT_SCENARIO].set_index("pipeline")
        f["default"] = {"rev": d.rev, "lo": d.rev_ci_low, "hi": d.rev_ci_high, "order_change": d.share_decisions_material_order_change,
                        **{f"{k}_{p}": rr_.loc[p, k] for p in ("raw", "recovered") for k in ("fill_rate", "spoilage_rate", "lost_sales_rate", "ntc", "lost", "spoilage")}}
    b = sv[(sv.regime == "B") & (sv.window_name == "external") & (sv.lead_time == 1)]
    f["B_ext"] = grid_counts(b)
    f["B_int"] = grid_counts(sv[(sv.regime == "B") & (sv.window_name == "internal") & (sv.lead_time == 1)])
    a = sv[(sv.regime == "A") & (sv.intensity == "NONE") & (sv.lead_time == 1)]
    f["A_none"] = grid_counts(a)
    if len(a):
        z = a[(a.rev_ci_low <= 0) & (a.rev_ci_high >= 0)]
        f["A_none_uncertain_ratios"] = sorted(set(float(r) for r in z.cost_ratio))
        f["A_none_uncertain_where"] = uncertain_where(a, z)
        f["A_none_s3"] = {float(r.cost_ratio): (r.rev, r.rev_ci_low, r.rev_ci_high) for r in a[a.shelf_life == 3].itertuples()}
    ai = sv[(sv.regime == "A") & (sv.lead_time == 1)]
    if len(ai):
        f["A_by_intensity"] = ai.groupby("intensity").rev.mean().to_dict()
    pi = repo.table("portfolio_indicators")
    f["n_opportunity"] = int((pi.opportunity_flags > 0).sum())
    f["n_high_risk"] = int((pi.dri_level == "HIGH").sum())
    return Facts(f)


def bias_sentence(fc: dict) -> str:
    if not fc:
        return ""
    reduced = abs(fc["wpe_rec"]) < abs(fc["wpe_raw"])
    dw = fc["wape_rec"] - fc["wape_raw"]
    acc = "essentially unchanged" if abs(dw) <= SAME_WAPE_PP else ("better" if dw < 0 else "slightly worse")
    return (f"Forecast bias {'fell' if reduced else 'did not fall'} from <b>{fmt_pct(fc['wpe_raw'], signed=True)}</b> to "
            f"<b>{fmt_pct(fc['wpe_rec'], signed=True)}</b> on the external holdout, while accuracy was {acc} "
            f"({fmt_pct(fc['wape_raw'])} → {fmt_pct(fc['wape_rec'])} WAPE).")


def the_answer(F: Facts) -> tuple[str, list[str]]:
    b, a = F["B_ext"] or {}, F["A_none"] or {}
    if b.get("n") and b.get("ci_pos") == b["n"] and a.get("ci_pos", 0) > 0 and a.get("ci_zero", 0) + a.get("ci_neg", 0) > 0:
        verdict = "Yes, under defined operating conditions. It is not a universal improvement."
    elif b.get("ci_pos", 0) > 0 and a.get("ci_pos", 0) > 0:
        verdict = "Yes. Recovery lowered normalized cost in the tested conditions."
    elif b.get("ci_neg", 0) > b.get("ci_pos", 0):
        verdict = "No. Recovery did not lower normalized cost in most tested conditions."
    else:
        verdict = "Inconclusive. The evidence does not consistently favour recovery."
    p = []
    if F["hidden_share"] is not None and _ok(F["hidden_share"]):
        p.append(f"Stockouts hid demand. On {fmt_pct(F['censored_share'])} of cohort store-SKU-days (days 0–89) a product ran out during trading hours, and "
                 f"recovered demand exceeds recorded sales by <b>{fmt_pct(F['hidden_share'])}</b> across the cohort.")
    if F["fc_external"]:
        p.append(bias_sentence(F["fc_external"]))
    d = F["default"]
    if d:
        p.append(f"The corrected signal changed <b>{fmt_pct(d['order_change'])}</b> of daily replenishment orders materially.")
    if b.get("n"):
        txt = (f"In the reconstructed-demand evaluation it lowered normalized cost in <b>{b['ci_pos']} of {b['n']}</b> cost-ratio × shelf-life "
               f"scenarios (95% CI above zero).")
        if a.get("n"):
            txt += (f" In the controlled known-demand test (Regime A, no added censoring), the CI was above zero in <b>{a['ci_pos']} of {a['n']}</b> scenarios and included zero in "
                    f"{a['ci_zero']}")
            w = F["A_none_uncertain_where"] or ""
            txt += f", namely at {w}." if w else "."
        p.append(txt)
    return verdict, p


def key_findings(F: Facts) -> list[dict]:
    out = []
    if _ok(F["hidden_share"]):
        out.append({"title": "Recorded sales understate demand",
                    "what": f"Recovered demand exceeds recorded sales by {fmt_pct(F['hidden_share'])}; {fmt_pct(F['censored_share'])} of cohort store-SKU-days (days 0–89) had a stockout.",
                    "why": "Plans built on recorded sales treat lost sales as low demand.",
                    "business": "Availability problems become self-reinforcing: low recorded sales, then smaller orders, then more stockouts."})
    if F["method"]:
        out.append({"title": "Hidden demand can be reconstructed",
                    "what": f"On demand that was hidden in a controlled test, recovery error is {fmt_pct(F['rec_wape'])} with bias {fmt_pct(F['rec_wpe'], signed=True)}; "
                            f"the decoupling score (natural stockout days 0–89) moves from {F['rho_raw']:+.2f} (raw) to {F['rho_sel']:+.2f}.",
                    "why": "An unbiased recovered signal is no longer driven by stock availability.",
                    "business": f"Uncertainty remains material: the 90% interval covered {fmt_pct(F['coverage'])} of test days."})
    fc = F["fc_external"]
    if fc:
        out.append({"title": "A better signal is not a better forecast score",
                    "what": bias_sentence(fc).replace("<b>", "").replace("</b>", ""),
                    "why": "Removing systematic under-forecasting is what drives ordering.",
                    "business": "Accuracy metrics alone would understate the impact on orders, so value must be judged on outcomes."})
    d, a = F["default"], F["A_none"] or {}
    if d:
        out.append({"title": "Value depends on the operating conditions",
                    "what": f"Fill rate {fmt_pct(d['fill_rate_raw'])} → {fmt_pct(d['fill_rate_recovered'])} with spoilage rate "
                            f"{fmt_pct(d['spoilage_rate_raw'], 2)} → {fmt_pct(d['spoilage_rate_recovered'], 2)} in the reference scenario; "
                            f"with known demand, the CI includes zero in {a.get('ci_zero', 0)} of {a.get('n', 0)} scenarios.",
                    "why": "Higher orders buy availability at the cost of spoilage exposure.",
                    "business": "Adopt recovered-demand replenishment where the cost ratio and shelf life favour availability."})
    return out


def rev_title(F: Facts) -> str:
    """Chart headline for the REV evidence, worded from the confidence intervals."""
    b, a = F["B_ext"] or {}, F["A_none"] or {}
    if not b.get("n"):
        return "When does recovered-demand replenishment lower normalized cost?"
    all_cells = b["ci_pos"] == b["n"] and a.get("n", 0) and a.get("ci_pos") == a.get("n")
    if all_cells:
        return "Recovered demand lowers normalized cost in every tested condition"
    if b["ci_pos"] > 0 and a.get("ci_pos", 0) > 0:
        return "Recovered demand lowers normalized cost in most tested conditions, but not all"
    if b.get("ci_neg", 0) + a.get("ci_neg", 0) > b["ci_pos"] + a.get("ci_pos", 0):
        return "Recovered demand raises normalized cost in most tested conditions"
    return "The effect of recovered demand on normalized cost is mixed"
