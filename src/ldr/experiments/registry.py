"""Append-only experiment registry (docs/experiment_registry.md)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from ldr.utils.hashing import config_hash
from ldr.utils.paths import REGISTRY_DIR, REPO_ROOT
from ldr.utils.resources import execution_env

REGISTRY_FILE = REGISTRY_DIR / "experiments.jsonl"


# Paths whose uncommitted changes make a run non-reproducible. Output artifacts are excluded:
# a run legitimately rewrites them before it is registered.
CODE_PATHS = ("src", "scripts", "configs", "pyproject.toml", "requirements.txt")


def code_commit() -> str:
    """Current HEAD SHA, suffixed with '+dirty' if code/config paths have uncommitted changes."""
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True).strip()
        dirty = subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", *CODE_PATHS], cwd=REPO_ROOT
        ).returncode != 0
        return sha + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


@dataclass
class ExperimentRecord:
    phase: int
    stage: str
    dataset_revision: str
    dataset_checksum: str
    seed: int | None
    config: dict
    results_location: str
    cohort_id: str | None = None
    cohort_hash: str | None = None
    recovery_model: str | None = None
    recovery_version: str | None = None
    forecast_model: str | None = None
    forecast_version: str | None = None
    masking_version: str | None = None
    simulation_version: str | None = None
    lead_time: int | None = None
    shelf_life: int | None = None
    Cu: float | None = None
    Co: float | None = None
    CR: float | None = None
    demand_signal: str | None = None
    regime: str | None = None
    status: str = "completed"
    notes: str = ""
    run_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    code_commit: str = field(default_factory=code_commit)
    execution_env: str = field(default_factory=execution_env)

    @property
    def config_hash(self) -> str:
        return config_hash(self.config)

    @property
    def experiment_id(self) -> str:
        ts = self.run_timestamp.replace("-", "").replace(":", "")[:15]
        return f"EXP-{self.phase}-{ts}-{self.config_hash[:8]}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("config")
        d["experiment_id"] = self.experiment_id
        d["config_hash"] = self.config_hash
        return d


def register(record: ExperimentRecord) -> str:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    with open(REGISTRY_FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record.to_dict(), sort_keys=True) + "\n")
    return record.experiment_id
