"""Non-sensitive build identity of the running app: package version, Git commit and process start time.

It lets a tester confirm which commit a deployed instance runs. Nothing here reads credentials.
Commit sources, in order: the ``LDR_BUILD_COMMIT`` environment variable (optional override for hosts
without a Git checkout), ``git`` on the checkout, then the files in ``.git`` read directly.
"""

from __future__ import annotations

import os
import re
import subprocess
import tomllib
from datetime import UTC, datetime
from functools import lru_cache

from ldr.utils.paths import REPO_ROOT

STARTED_AT = datetime.now(UTC)
_SHA = re.compile(r"^[0-9a-f]{7,40}$")


def _version() -> str:
    try:
        return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except Exception:
        return "unknown"


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, timeout=3, check=True)
        return out.stdout.strip() or None
    except Exception:
        return None


def _commit_from_files() -> tuple[str | None, str | None]:
    """(sha, branch) from .git/HEAD, loose refs or packed-refs, without running git."""
    git = REPO_ROOT / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
    except Exception:
        return None, None
    if not head.startswith("ref:"):
        return (head if _SHA.match(head) else None), None
    ref = head.split(":", 1)[1].strip()
    branch = ref.removeprefix("refs/heads/")
    loose = git / ref
    if loose.exists():
        sha = loose.read_text(encoding="utf-8").strip()
        return (sha if _SHA.match(sha) else None), branch
    try:
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref and _SHA.match(parts[0]):
                return parts[0], branch
    except Exception:
        pass
    return None, branch


@lru_cache(maxsize=1)
def build_info() -> dict:
    sha = os.environ.get("LDR_BUILD_COMMIT", "").strip().lower() or None
    source = "env" if sha else None
    branch = date = None
    if not sha:
        sha = _git("rev-parse", "HEAD")
        if sha:
            source = "git"
            branch = _git("rev-parse", "--abbrev-ref", "HEAD")
            date = _git("log", "-1", "--format=%cI")
    if not sha:
        sha, branch = _commit_from_files()
        source = "git-files" if sha else None
    if sha and not _SHA.match(sha):
        sha, source = None, None
    return {"version": _version(), "commit": sha, "commit_short": sha[:7] if sha else None, "branch": branch,
            "commit_date": date, "source": source, "started_at": STARTED_AT.strftime("%Y-%m-%d %H:%M UTC")}


def build_label() -> str:
    b = build_info()
    commit = b["commit_short"] or "commit unknown"
    where = f"{b['branch']}@{commit}" if b["branch"] and b["branch"] != "HEAD" else commit
    return f"DemandLens v{b['version']} · {where} · started {b['started_at']}"
