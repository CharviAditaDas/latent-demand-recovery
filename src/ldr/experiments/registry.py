"""Append-only experiment registry (docs/experiment_registry.md).

Provenance rule: a run is ``clean`` only if every code/config path is identical to HEAD.
That means no modified, staged, deleted or untracked file, and no *ignored* file other
than known build caches (``__pycache__``, ``*.pyc``, ``*.egg-info``). A plain
``git diff HEAD`` misses untracked and ignored files, so ``git status`` is used instead.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import lru_cache

from ldr.utils.hashing import config_hash
from ldr.utils.paths import REGISTRY_DIR, REPO_ROOT
from ldr.utils.resources import execution_env

REGISTRY_FILE = REGISTRY_DIR / "experiments.jsonl"

# Paths whose state determines what a run computed. Output artifacts are excluded:
# a run legitimately rewrites them before it is registered.
CODE_PATHS = ("src", "scripts", "configs", "pyproject.toml", "requirements.txt")
_BENIGN_IGNORED = ("__pycache__/", ".pyc", ".egg-info/", ".egg-info")
ASSUMPTION_FILES = ("docs/assumption_register.md", "docs/decision_log.md")


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL)


def provenance_issues() -> list[str]:
    """Every code/config path that differs from HEAD, as ``git status`` porcelain lines."""
    out = _git("status", "--porcelain=v1", "--untracked-files=all", "--ignored=matching", "--", *CODE_PATHS)
    issues = []
    for line in out.splitlines():
        if not line.strip():
            continue
        code, path = line[:2], line[3:]
        if code == "!!" and any(b in path for b in _BENIGN_IGNORED):
            continue
        issues.append(line)
    return issues


@lru_cache(maxsize=1)
def _head() -> str:
    return _git("rev-parse", "HEAD").strip()


def provenance() -> dict:
    """Commit SHA, clean flag and the exact issues that make a run unclean."""
    try:
        sha = _head()
        issues = provenance_issues()
    except (OSError, subprocess.CalledProcessError):
        return {"commit": "unknown", "clean": False, "issues": ["git unavailable"]}
    return {"commit": sha, "clean": not issues, "issues": issues}


def code_commit() -> str:
    """HEAD SHA, suffixed with '+dirty' unless the provenance check is clean."""
    p = provenance()
    return p["commit"] + ("" if p["clean"] else "+dirty")


def assumptions_version() -> str:
    """Content hash of the assumption register and decision log (``AR-<12 hex>``)."""
    h = hashlib.sha256()
    for rel in ASSUMPTION_FILES:
        path = REPO_ROOT / rel
        h.update(rel.encode())
        h.update(path.read_bytes() if path.exists() else b"<missing>")
    return "AR-" + h.hexdigest()[:12]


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
    scenario_id: str | None = None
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
    provenance: dict = field(default_factory=provenance)
    assumptions_version: str = field(default_factory=assumptions_version)
    execution_env: str = field(default_factory=execution_env)

    @property
    def code_commit(self) -> str:
        return self.provenance["commit"] + ("" if self.provenance["clean"] else "+dirty")

    @property
    def clean(self) -> bool:
        return bool(self.provenance.get("clean"))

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
        prov = d.pop("provenance")
        d["experiment_id"] = self.experiment_id
        d["config_hash"] = self.config_hash
        d["code_commit"] = self.code_commit
        d["clean"] = self.clean
        d["provenance_issues"] = prov.get("issues", [])
        return d


def register(record: ExperimentRecord) -> str:
    REGISTRY_DIR.mkdir(parents=True, exist_ok=True)
    with open(REGISTRY_FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record.to_dict(), sort_keys=True) + "\n")
    return record.experiment_id


def load_registry() -> list[dict]:
    if not REGISTRY_FILE.exists():
        return []
    return [json.loads(line) for line in REGISTRY_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
