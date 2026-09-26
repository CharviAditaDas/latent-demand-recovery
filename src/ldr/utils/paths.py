"""Repository and dataset paths. The dataset directory is environment-configurable."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = REPO_ROOT / "configs"
ARTIFACTS_DIR = REPO_ROOT / "artifacts"
MANIFEST_DIR = ARTIFACTS_DIR / "manifests"
REPORTS_DIR = ARTIFACTS_DIR / "reports"
REGISTRY_DIR = ARTIFACTS_DIR / "registry"


def _load_dotenv() -> None:
    """Minimal .env reader (no extra dependency); existing env vars take precedence."""
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def dataset_dir(config_default: str | None = None) -> Path:
    """Resolve the dataset directory: LDR_DATASET_DIR env var, else the configured default."""
    _load_dotenv()
    value = os.environ.get("LDR_DATASET_DIR") or config_default
    if not value:
        raise RuntimeError("Dataset directory not configured (set LDR_DATASET_DIR or configs/data.yaml).")
    return Path(value)
