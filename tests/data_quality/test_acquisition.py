import hashlib
import json

import pytest

from ldr.data.acquisition import ChecksumMismatch, check_schema, download_file, normalize_type
from ldr.utils.config import load_config
from ldr.utils.paths import MANIFEST_DIR


def test_normalize_arrow_types():
    assert normalize_type("double") == "float64"
    assert normalize_type("large_string") == "string"
    assert normalize_type("list<element: double>") == "list<float64>"
    assert normalize_type("list<item: int32>") == "list<int32>"


def test_check_schema_detects_missing_and_mismatch():
    expected = {"a": "int64", "b": "list<float64>"}
    actual = [{"name": "a", "type": "int32"}, {"name": "c", "type": "string"}]
    r = check_schema(actual, expected)
    assert r["missing"] == ["b"]
    assert r["unexpected"] == ["c"]
    assert "a" in r["type_mismatches"]
    assert not r["ok"]


def test_download_verifies_checksum(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"hello")
    good = hashlib.sha256(b"hello").hexdigest()
    dest = tmp_path / "out" / "f.bin"
    assert download_file(src.as_uri(), dest, good, 5) == good
    assert dest.read_bytes() == b"hello"


def test_download_rejects_bad_checksum_and_leaves_no_file(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"hello")
    dest = tmp_path / "out" / "f.bin"
    with pytest.raises(ChecksumMismatch):
        download_file(src.as_uri(), dest, "0" * 64)
    assert not dest.exists()
    assert not dest.with_suffix(".bin.part").exists()


@pytest.mark.dataset
def test_committed_manifest_is_verified_and_matches_config():
    path = MANIFEST_DIR / "dataset_manifest.json"
    if not path.exists():
        pytest.skip("dataset manifest not generated yet")
    m = json.loads(path.read_text(encoding="utf-8"))
    cfg = load_config("data")["dataset"]
    assert m["status"] == "VERIFIED"
    assert m["revision"] == cfg["revision"]
    by_split = {f["split"]: f for f in m["files"]}
    for split, spec in cfg["files"].items():
        assert by_split[split]["sha256"] == spec["expected_sha256"]
        assert by_split[split]["num_rows"] == spec["expected_rows"]
