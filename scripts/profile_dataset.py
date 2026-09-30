"""Diagnostic population profiling for the decision-resolution gate (NO modelling).

Usage:  python scripts/profile_dataset.py [--chunks 10] [--sample-stores N]

Outputs (committed, compact):
  artifacts/reports/profiling/profile.json          aggregate diagnostics + run metadata
  artifacts/reports/profiling/series_summary.parquet one row per store-SKU (50k rows)
  artifacts/reports/profiling/per_date.csv           one row per date x split

Verifies dataset checksums against the committed manifest before profiling.
``--sample-stores`` is for development smoke tests only; its outputs go to a temp dir.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from ldr.utils.resources import ResourceGuard, apply_thread_limits

apply_thread_limits()

import psutil  # noqa: E402

from ldr.data import profiling as P  # noqa: E402
from ldr.data.splits import split_from_data  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.utils.config import load_config  # noqa: E402
from ldr.utils.hashing import sha256_file  # noqa: E402
from ldr.utils.paths import MANIFEST_DIR, REPO_ROOT, REPORTS_DIR, dataset_dir  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", type=int, default=20)
    ap.add_argument("--sample-stores", type=int, default=0, help="dev smoke test on the first N stores")
    args = ap.parse_args()

    prov = provenance()
    commit = prov["commit"] + ("" if prov["clean"] else "+dirty")
    cfg = load_config("data")
    ddir = dataset_dir(cfg.get("local_dataset_dir"))
    manifest = json.loads((MANIFEST_DIR / "dataset_manifest.json").read_text(encoding="utf-8"))
    paths = {}
    for f in manifest["files"]:
        p = ddir / f["local_filename"]
        if sha256_file(p) != f["sha256"]:
            sys.exit(f"STOP: {p.name} does not match the committed manifest checksum")
        paths[f["split"]] = p
    print("Checksums match manifest.")

    train, eval_ = paths["train"], paths["eval"]
    tmp = None
    if args.sample_stores:
        import polars as pl

        tmp = Path(tempfile.mkdtemp(prefix="ldr_smoke_"))
        stores = pl.scan_parquet(train).select("store_id").unique().sort("store_id").head(args.sample_stores).collect()["store_id"].to_list()
        for name, src in (("train", train), ("eval", eval_)):
            pl.scan_parquet(src).filter(pl.col("store_id").is_in(stores)).sink_parquet(tmp / f"{name}.parquet")
        train, eval_ = tmp / "train.parquet", tmp / "eval.parquet"
        out_dir = tmp / "out"
    else:
        out_dir = REPORTS_DIR / "profiling"
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    with ResourceGuard() as guard:
        split = split_from_data(train, eval_) if not args.sample_stores else None
        scal = {"train": P.scalar_quality(train), "eval": P.scalar_quality(eval_, include_sales=False)}
        ids = P.id_consistency(train, eval_)
        res = P.run_profile(train, eval_, n_chunks=args.chunks, guard=guard)
        guard.check()
    runtime = time.perf_counter() - t0

    res["series"].write_parquet(out_dir / "series_summary.parquet", compression="zstd", compression_level=19)
    res["per_date"].write_csv(out_dir / "per_date.csv")
    profile = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_commit": commit,
        "dataset_revision": manifest["revision"],
        "dataset_sha256": {f["split"]: f["sha256"] for f in manifest["files"]},
        "smoke_test_sample_stores": args.sample_stores or None,
        "environment": {
            "execution_env": os.environ.get("LDR_EXECUTION_ENV", "local"),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "ram_total_gb": round(psutil.virtual_memory().total / 1e9, 2),
            "threads_cap": os.environ.get("POLARS_MAX_THREADS"),
        },
        "runtime_seconds": round(runtime, 1),
        "resource_usage": guard.summary(),
        "date0": res["date0"],
        "n_dates": res["n_dates"],
        "split": split.as_dict() if split else None,
        "scalar_quality": scal,
        "id_consistency": ids,
        "hourly": P.accumulator_to_dict(res["acc"]),
    }
    with open(out_dir / "profile.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(profile, indent=2, default=str) + "\n")
    print(f"runtime {runtime:.1f}s, peak RSS {guard.peak_rss_gb:.2f} GB -> {out_dir}")

    if tmp is not None:  # smoke mode: never leave dataset subsets on disk
        shutil.rmtree(tmp, ignore_errors=True)
        return
    if not args.sample_stores:
        register(
            ExperimentRecord(
                phase=2,
                stage="population_profiling",
                dataset_revision=manifest["revision"],
                dataset_checksum="+".join(f["sha256"] for f in manifest["files"]),
                seed=None,
                config={"chunks": args.chunks, "tol": 1e-6, "module": "ldr.data.profiling"},
                results_location=str(out_dir.relative_to(REPO_ROOT).as_posix()),
                notes="Population profiling (methodology v2 sec. 5). Diagnostic only; tier/cohort inputs use TRAIN days 0-55.",
                provenance=prov,
            )
        )


if __name__ == "__main__":
    main()
