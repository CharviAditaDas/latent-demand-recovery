"""Download the pinned FreshRetailNet-50K revision into the configured dataset directory.

Usage:  python scripts/download_dataset.py [--force]

- Skips files that already exist with the correct SHA-256 (idempotent).
- Confirms the expected SHA-256 against the live Hugging Face API for the pinned revision.
- Writes only to LDR_DATASET_DIR / configs/data.yaml:local_dataset_dir. No HF cache.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request

from ldr.data.acquisition import HF_API_REVISION, download_file, file_specs, resolve_url
from ldr.utils.config import load_config
from ldr.utils.hashing import sha256_file
from ldr.utils.paths import dataset_dir


def check_remote_pointers(repo_id: str, revision: str, specs) -> None:
    url = HF_API_REVISION.format(repo_id=repo_id, revision=revision)
    with urllib.request.urlopen(url, timeout=60) as r:
        meta = json.load(r)
    if meta.get("sha") != revision:
        sys.exit(f"STOP: HF resolved revision {meta.get('sha')} != pinned {revision}")
    remote = {s["rfilename"]: s for s in meta.get("siblings", [])}
    for spec in specs:
        s = remote.get(spec.remote_path)
        if s is None:
            sys.exit(f"STOP: {spec.remote_path} not present at pinned revision")
        lfs_sha = (s.get("lfs") or {}).get("sha256")
        if lfs_sha != spec.expected_sha256 or s.get("size") != spec.expected_size_bytes:
            sys.exit(f"STOP: HF pointer for {spec.remote_path} disagrees with configs/data.yaml")
    print(f"HF API confirms revision {revision} and expected checksums.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download even if a verified file exists")
    args = ap.parse_args()

    cfg = load_config("data")
    ds = cfg["dataset"]
    specs = file_specs(cfg)
    target = dataset_dir(cfg.get("local_dataset_dir"))
    target.mkdir(parents=True, exist_ok=True)
    print(f"Dataset directory: {target}")

    check_remote_pointers(ds["repo_id"], ds["revision"], specs)

    for spec in specs:
        dest = target / spec.local_filename
        if dest.exists() and not args.force:
            if sha256_file(dest) == spec.expected_sha256:
                print(f"[skip] {spec.local_filename} already present and verified")
                continue
            print(f"[redo] {spec.local_filename} present but checksum differs; re-downloading")
        url = resolve_url(ds["repo_id"], ds["revision"], spec.remote_path)
        print(f"[get ] {spec.remote_path} ({spec.expected_size_bytes / 1e6:.1f} MB)")
        digest = download_file(url, dest, spec.expected_sha256, spec.expected_size_bytes)
        print(f"[ ok ] {spec.local_filename} sha256={digest}")


if __name__ == "__main__":
    main()
