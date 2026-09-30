"""Phase 3: automated frozen-cohort selection (methodology v2 §6).

Usage:  python scripts/build_cohort.py

Inputs: artifacts/reports/profiling/series_summary.parquet (TRAIN-window statistics only).
Outputs: artifacts/cohort/{cohort_manifest.json, cohort_members.csv, size_selection.json,
         representativeness.json, population_tiers.csv}
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import polars as pl

from ldr.cohort.selection import CANDIDATE_SIZES, Criteria, eligible_population, select_cohort
from ldr.experiments.registry import ExperimentRecord, provenance, register
from ldr.utils.hashing import id_set_hash
from ldr.utils.paths import ARTIFACTS_DIR, MANIFEST_DIR, REPO_ROOT, REPORTS_DIR

COHORT_SEED = 1000
DIAG_SEEDS = tuple(range(8000, 8005))
OUT = ARTIFACTS_DIR / "cohort"


def main() -> None:
    prov = provenance()
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    series = pl.read_parquet(REPORTS_DIR / "profiling" / "series_summary.parquet")
    pop, excl, thr = eligible_population(series)
    crit = Criteria()
    cohort, results = select_cohort(pop, COHORT_SEED, DIAG_SEEDS, CANDIDATE_SIZES, crit)
    n = cohort.height

    members = cohort.select(
        "store_id", "product_id", "city_id", "management_group_id", "first_category_id", "second_category_id",
        "third_category_id", "volume_tier", "stockout_tier", "design_weight",
    ).sort("store_id", "product_id")
    config = {
        "algorithm": "implicit stratification + systematic sampling (proportional, self-weighting)",
        "sort_keys": ["volume_tier", "stockout_tier", "city_id", "first_category_id", "trn_total_sales", "seeded_random"],
        "candidate_sizes": list(CANDIDATE_SIZES),
        "criteria": crit.__dict__,
        "seed": COHORT_SEED,
        "diagnostic_seeds": list(DIAG_SEEDS),
        "tiers": thr,
        "eligibility": "complete series: 97 dates, 97 rows, 0 malformed, 0 invalid days, 56 valid TRAIN days (D-020)",
        "statistics_window": "TRAIN days 0-55 only",
    }
    chash = id_set_hash(members.select("store_id", "product_id").rows(), extra={"config": config, "revision": manifest["revision"]})
    cohort_id = f"COH-{n}-{chash[:8]}"
    OUT.mkdir(parents=True, exist_ok=True)
    members.write_csv(OUT / "cohort_members.csv")
    pop.select("store_id", "product_id", "city_id", "first_category_id", "volume_tier", "stockout_tier",
               "trn_total_sales", "trn_so_share_window", "trn_observable_day_share").sort("store_id", "product_id") \
        .write_csv(OUT / "population_tiers.csv")
    size_sel = [{k: v for k, v in r.items() if k not in ("_sample", "representativeness")} for r in results]
    rep = next(r for r in results if r["n"] == n)["representativeness"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cm = {
        "cohort_id": cohort_id,
        "cohort_hash": chash,
        "cohort_version": "1.0",
        "n_series": n,
        "selected_size_rule": "smallest candidate size meeting all predefined criteria",
        "population_eligible": pop.height,
        "population_excluded": excl.height,
        "dataset_revision": manifest["revision"],
        "dataset_checksum": {f["split"]: f["sha256"] for f in manifest["files"]},
        "selection_timestamp_utc": now,
        "code_commit": prov["commit"] + ("" if prov["clean"] else "+dirty"),
        "config": config,
        "weights": {"design_weight": pop.height / n, "note": "constant: proportional allocation, no reweighting needed"},
    }
    for name, obj in (("cohort_manifest.json", cm), ("size_selection.json", size_sel), ("representativeness.json", rep)):
        with open(OUT / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, indent=2, default=str) + "\n")
    with open(OUT / "exclusion_log.csv", "w", encoding="utf-8", newline="\n") as f:
        f.write("store_id,product_id,reason\n")
        for r in excl.select("store_id", "product_id", "reason").iter_rows():
            f.write(",".join(map(str, r)) + "\n")
    register(ExperimentRecord(
        phase=3, stage="cohort_selection", dataset_revision=manifest["revision"],
        dataset_checksum="+".join(f["sha256"] for f in manifest["files"]), seed=COHORT_SEED, config=config,
        results_location=str(OUT.relative_to(REPO_ROOT).as_posix()), cohort_id=cohort_id, cohort_hash=chash,
        notes=f"Selected n={n} of candidates {list(CANDIDATE_SIZES)}; eligible population {pop.height}.",
        provenance=prov,
    ))
    for r in size_sel:
        print(r["n"], "PASS" if r["passes"] else "fail", r["checks"], "maxSMD=%.4f maxTVD=%.4f minCell=%d" % (r["max_abs_smd"], r["max_tvd"], r["min_cell"]), r["stability_cv"])
    print(cohort_id, chash)


if __name__ == "__main__":
    main()
