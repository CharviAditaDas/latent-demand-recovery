import pytest

from ldr.utils.config import UnresolvedDecisionError, load_config, require
from ldr.utils.hashing import config_hash, id_set_hash, sha256_file


def test_config_hash_is_key_order_invariant():
    assert config_hash({"a": 1, "b": {"x": 2, "y": 3}}) == config_hash({"b": {"y": 3, "x": 2}, "a": 1})


def test_config_hash_changes_with_value():
    assert config_hash({"a": 1}) != config_hash({"a": 2})


def test_id_set_hash_is_order_invariant():
    assert id_set_hash([(1, 2), (3, 4)]) == id_set_hash([(3, 4), (1, 2)])


def test_sha256_file_known_value(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"abc")
    assert sha256_file(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_require_refuses_open_decision():
    cfg = {"temporal_split": {"train_end": None}}
    with pytest.raises(UnresolvedDecisionError, match="D-001"):
        require(cfg, "temporal_split.train_end", "D-001")


def test_require_returns_value():
    assert require({"a": {"b": 7}}, "a.b") == 7


def test_frozen_spec_values_in_configs():
    """Guard against silent edits to frozen specification values."""
    rec = load_config("recovery")
    fc = load_config("forecasting")
    sim = load_config("simulation")
    sc = load_config("scenarios")
    assert rec["masking"]["replications"] == 5
    assert rec["recovery"]["methods"] == ["seasonal_profile", "tobit", "gbm"]
    assert rec["confidence"]["coverage"] == 0.90
    assert fc["forecasting"]["horizon_days"] == 7
    assert fc["forecasting"]["quantiles"] == [0.20, 0.3333, 0.50, 0.6667, 0.80]
    assert sim["simulation"]["burn_in_days"] == 7
    assert sim["simulation"]["lead_time_days"] == 1
    assert sim["simulation"]["shelf_life_scenarios"] == [1, 3, 5, 7]
    assert sim["simulation"]["issuing"] == "FEFO"
    assert [s["cu_co"] for s in sc["cost_scenarios"]] == [0.25, 0.5, 1.0, 2.0, 4.0]
    for s in sc["cost_scenarios"]:
        assert s["cr"] == pytest.approx(s["cu_co"] / (1 + s["cu_co"]), abs=1e-4)


@pytest.mark.parametrize(
    "name", ["data", "cohort", "recovery", "forecasting", "simulation", "scenarios", "application"]
)
def test_every_config_parses(name):
    assert isinstance(load_config(name), dict)
