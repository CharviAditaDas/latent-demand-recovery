"""Deterministic hashing for files, configurations and ID sets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

_CHUNK = 1024 * 1024


def sha256_file(path: str | Path) -> str:
    """Stream a file through SHA-256 (constant memory)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> str:
    """JSON with sorted keys and fixed separators, so equal configs serialize identically."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def config_hash(config: dict) -> str:
    """SHA-256 of the canonical JSON form of a resolved configuration."""
    return hashlib.sha256(canonical_json(config).encode("utf-8")).hexdigest()


def id_set_hash(ids: Iterable[Any], extra: dict | None = None) -> str:
    """Order-independent hash of a set of IDs (e.g. cohort members) plus optional metadata."""
    payload = {"ids": sorted(canonical_json(i) for i in ids), "extra": extra or {}}
    return config_hash(payload)
