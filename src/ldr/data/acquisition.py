"""Dataset acquisition and verification for the pinned FreshRetailNet-50K revision.

Files are streamed directly into the configured dataset directory (no Hugging Face cache),
hashed while downloading, verified against the expected SHA-256, and only then atomically
renamed into place. Nothing is ever written elsewhere on disk.
"""

from __future__ import annotations

import hashlib
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pyarrow.parquet as pq

from ldr.utils.hashing import sha256_file

HF_RESOLVE = "https://huggingface.co/datasets/{repo_id}/resolve/{revision}/{path}"
HF_API_REVISION = "https://huggingface.co/api/datasets/{repo_id}/revision/{revision}?blobs=true"
_CHUNK = 1024 * 1024


class ChecksumMismatch(RuntimeError):
    pass


@dataclass(frozen=True)
class FileSpec:
    split: str
    remote_path: str
    local_filename: str
    expected_sha256: str
    expected_size_bytes: int
    expected_rows: int


def file_specs(data_cfg: dict) -> list[FileSpec]:
    return [FileSpec(split=split, **spec) for split, spec in data_cfg["dataset"]["files"].items()]


def resolve_url(repo_id: str, revision: str, remote_path: str) -> str:
    return HF_RESOLVE.format(repo_id=repo_id, revision=revision, path=remote_path)


def download_file(url: str, dest: Path, expected_sha256: str, expected_size: int | None = None) -> str:
    """Stream ``url`` to ``dest`` with incremental SHA-256; verify before the atomic rename.

    Returns the verified SHA-256. On mismatch the partial file is removed and
    ``ChecksumMismatch`` is raised, so an unverified file never appears at ``dest``.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    h = hashlib.sha256()
    size = 0
    headers = {"User-Agent": "ldr-research/0.1"}
    token = os.environ.get("HF_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(part, "wb") as out:
            for chunk in iter(lambda: resp.read(_CHUNK), b""):
                out.write(chunk)
                h.update(chunk)
                size += len(chunk)
        digest = h.hexdigest()
        if expected_size is not None and size != expected_size:
            raise ChecksumMismatch(f"{dest.name}: size {size} != expected {expected_size}")
        if digest != expected_sha256:
            raise ChecksumMismatch(f"{dest.name}: sha256 {digest} != expected {expected_sha256}")
        os.replace(part, dest)
        return digest
    finally:
        if part.exists():
            part.unlink()


def verify_local_file(path: Path, spec: FileSpec) -> dict:
    """Recompute SHA-256 and read Parquet metadata (footer only; no data pages loaded)."""
    digest = sha256_file(path)
    meta = pq.ParquetFile(path)
    schema = [{"name": f.name, "type": str(f.type)} for f in meta.schema_arrow]
    return {
        "split": spec.split,
        "remote_path": spec.remote_path,
        "local_filename": spec.local_filename,
        "size_bytes": path.stat().st_size,
        "sha256": digest,
        "sha256_expected_hf_lfs": spec.expected_sha256,
        "sha256_match": digest == spec.expected_sha256,
        "num_rows": meta.metadata.num_rows,
        "expected_rows": spec.expected_rows,
        "rows_match": meta.metadata.num_rows == spec.expected_rows,
        "num_row_groups": meta.metadata.num_row_groups,
        "schema": schema,
    }


_TYPE_ALIASES = {"double": "float64", "large_string": "string", "large_utf8": "string", "utf8": "string"}


def normalize_type(arrow_type: str) -> str:
    """Map Arrow type strings (e.g. ``list<element: double>``) to the config's spelling."""
    t = arrow_type.strip()
    if t.startswith(("list<", "large_list<")):
        inner = t[t.index("<") + 1 : -1]
        inner = inner.split(":", 1)[1].strip() if ":" in inner else inner
        return f"list<{normalize_type(inner)}>"
    return _TYPE_ALIASES.get(t, t)


def check_schema(actual: list[dict], expected: dict[str, str]) -> dict:
    actual_map = {c["name"]: normalize_type(c["type"]) for c in actual}
    missing = sorted(set(expected) - set(actual_map))
    unexpected = sorted(set(actual_map) - set(expected))
    type_mismatches = {
        k: {"expected": v, "actual": actual_map[k]}
        for k, v in expected.items()
        if k in actual_map and actual_map[k] != v
    }
    return {
        "expected_fields_present": not missing,
        "missing": missing,
        "unexpected": unexpected,
        "type_mismatches": type_mismatches,
        "ok": not missing and not type_mismatches,
    }


def basic_integrity(path: Path) -> dict:
    """Row/series/date counts using a column-projected lazy scan (light I/O and memory)."""
    import polars as pl

    lf = pl.scan_parquet(path).select("store_id", "product_id", "dt")
    out = lf.select(
        pl.len().alias("rows"),
        pl.struct("store_id", "product_id").n_unique().alias("distinct_series"),
        pl.col("dt").n_unique().alias("distinct_dates"),
        pl.col("dt").min().alias("min_dt"),
        pl.col("dt").max().alias("max_dt"),
        pl.struct("store_id", "product_id", "dt").n_unique().alias("distinct_store_sku_dt"),
    ).collect()
    rec = out.row(0, named=True)
    rec["duplicate_store_sku_dt_rows"] = rec["rows"] - rec["distinct_store_sku_dt"]
    return {k: (str(v) if k in ("min_dt", "max_dt") else int(v)) for k, v in rec.items()}
