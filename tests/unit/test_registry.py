import subprocess

import pytest

from ldr.experiments import registry as R


def _fake_status(monkeypatch, out: str):
    def fake_git(*args):
        if args[0] == "status":
            return out
        if args[0] == "rev-parse":
            return "abc123\n"
        raise AssertionError(args)

    monkeypatch.setattr(R, "_git", fake_git)
    R._head.cache_clear()


@pytest.mark.parametrize(
    "line",
    [
        " M src/ldr/utils/config.py",  # modified
        "M  configs/data.yaml",  # staged
        " D scripts/verify_dataset.py",  # deleted / missing
        "?? src/ldr/new_module.py",  # untracked
        "!! src/ldr/data/profiling.py",  # ignored source file (the historical .gitignore bug)
    ],
)
def test_any_code_change_is_unclean(monkeypatch, line):
    _fake_status(monkeypatch, line + "\n")
    p = R.provenance()
    assert not p["clean"] and p["issues"] == [line]
    assert R.code_commit().endswith("+dirty")


def test_benign_ignored_caches_do_not_make_run_unclean(monkeypatch):
    _fake_status(monkeypatch, "!! src/ldr/__pycache__/x.pyc\n!! src/ldr.egg-info/\n")
    assert R.provenance()["clean"] and R.code_commit() == "abc123"


def test_record_cannot_claim_clean_when_provenance_is_dirty(monkeypatch):
    _fake_status(monkeypatch, "?? src/ldr/new.py\n")
    rec = R.ExperimentRecord(phase=0, stage="t", dataset_revision="r", dataset_checksum="c", seed=1, config={}, results_location="x")
    d = rec.to_dict()
    assert d["clean"] is False and d["code_commit"] == "abc123+dirty" and d["provenance_issues"]
    assert d["assumptions_version"].startswith("AR-")


def test_git_failure_is_unclean(monkeypatch):
    def boom(*a):
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(R, "_git", boom)
    R._head.cache_clear()
    assert R.provenance()["clean"] is False
