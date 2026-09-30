"""Verify the local dataset copy and write artifacts/manifests/dataset_manifest.json.

Usage:  python scripts/verify_dataset.py

Checks: files exist, SHA-256 vs pinned HF LFS hash, Parquet schema vs configs/data.yaml,
row counts vs dataset card, and basic series/date integrity (lazy column-projected scan).
Exits non-zero (STOP) on any failure.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from ldr.utils.resources import ResourceGuard, apply_thread_limits

apply_thread_limits()

from ldr.data.acquisition import basic_integrity, check_schema, file_specs, verify_local_file  # noqa: E402
from ldr.experiments.registry import ExperimentRecord, provenance, register  # noqa: E402
from ldr.utils.config import load_config  # noqa: E402
from ldr.utils.paths import MANIFEST_DIR, REPO_ROOT, dataset_dir  # noqa: E402


def main() -> None:
    cfg = load_config("data")
    ds = cfg["dataset"]
    target = dataset_dir(cfg.get("local_dataset_dir"))
    specs = file_specs(cfg)
    prov = provenance()  # captured before any output is written
    commit = prov["commit"] + ("" if prov["clean"] else "+dirty")
    failures: list[str] = []

    files, integrity, schema_checks = [], {}, {}
    with ResourceGuard() as guard:
        for spec in specs:
            path = target / spec.local_filename
            if not path.exists():
                failures.append(f"missing file: {spec.local_filename}")
                continue
            info = verify_local_file(path, spec)
            files.append(info)
            if not info["sha256_match"]:
                failures.append(f"sha256 mismatch: {spec.local_filename}")
            if not info["rows_match"]:
                failures.append(f"row count {info['num_rows']} != expected {spec.expected_rows}: {spec.local_filename}")
            sc = check_schema(info["schema"], cfg["schema"]["expected_fields"])
            schema_checks[spec.split] = sc
            if not sc["ok"]:
                failures.append(f"schema problem in {spec.local_filename}: {sc}")
            integrity[spec.split] = basic_integrity(path)
            guard.check()

    manifest = {
        "manifest_version": "1.0",
        "dataset": ds["repo_id"],
        "dataset_version": ds["version"],
        "revision": ds["revision"],
        "license": ds["license"],
        "source_url": f"https://huggingface.co/datasets/{ds['repo_id']}",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "verified_by": f"scripts/verify_dataset.py @ {commit}",
        "files": files,
        "schema_check": schema_checks,
        "basic_integrity": integrity,
        "resource_usage": guard.summary(),
        "status": "VERIFIED" if not failures else "FAILED",
        "failures": failures,
    }
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    out = MANIFEST_DIR / "dataset_manifest.json"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: manifest[k] for k in ("status", "failures", "basic_integrity", "resource_usage")}, indent=2))

    if not failures:
        register(
            ExperimentRecord(
                phase=1,
                stage="dataset_verification",
                dataset_revision=ds["revision"],
                dataset_checksum="+".join(f["sha256"] for f in files),
                seed=None,
                config={"data": cfg["dataset"], "schema": cfg["schema"]},
                results_location=str(out.relative_to(REPO_ROOT).as_posix()),
                notes="Dataset acquisition and checksum/schema/integrity verification.",
                provenance=prov,
            )
        )
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
