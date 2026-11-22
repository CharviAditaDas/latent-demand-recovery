"""Headless checks of the UAT closure fixes against the committed serving tables (offline backend)."""

import pytest

from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT

VIEWS = REPO_ROOT / "app" / "streamlit" / "views"
pytestmark = pytest.mark.skipif(not (ARTIFACTS_DIR / "app" / "portfolio_indicators.parquet").exists(), reason="serving tables not generated")


def _run(page, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("DATABASE_URL", "")
    at = AppTest.from_file(str(VIEWS / page), default_timeout=120).run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _text(at) -> str:
    return " ".join(m.value for m in at.markdown)


def test_economic_impact_filter_partitions_the_cohort(monkeypatch):  # UAT DL-04
    at = _run("07_where_to_act.py", monkeypatch)
    sel = at.selectbox(key="pf_impact")
    assert sel.options == ["Any", "Recovered better (REV > 0)", "Raw better (REV < 0)", "Equal cost (REV = 0)"]
    assert "4,519 + 460 + 21 = 5,000" in _text(at)
    counts = {}
    for value in ("recovered", "raw", "equal"):
        sel.set_value(value).run()
        assert not at.exception
        counts[value] = int(next(m.value for m in at.markdown if "Store-SKUs in view" in m.value).split('class="v">')[1].split("<")[0].replace(",", ""))
    assert counts == {"recovered": 4519, "raw": 460, "equal": 21} and sum(counts.values()) == 5000


def test_filter_labels_are_user_facing(monkeypatch):  # UAT DL-03
    at = _run("07_where_to_act.py", monkeypatch)
    conf = at.multiselect(key="pf_recovery_confidence")
    assert conf.options == ["High", "Medium", "Low", "Not needed (fully observed)"]
    assert at.multiselect(key="pf_stockout_tier").options == ["Low", "Medium", "High"]
    assert at.multiselect(key="pf_dri_level").options == ["High", "Medium", "Low"]
    conf.select("NOT_NEEDED").run()  # the stored value still drives the filter
    assert "of 5,000 in the frozen cohort" in _text(at) and ">120<" in _text(at)


def test_decision_room_shelf_life_grammar(monkeypatch):  # UAT DL-01
    at = _run("08_decision_room.py", monkeypatch)
    at.select_slider(key="dr_shelf").set_value(1).run()
    txt = _text(at)
    assert "1 day · 1 day<" in txt and "1 days" not in txt
    at.select_slider(key="dr_shelf").set_value(7).run()
    assert "1 day · 7 days" in _text(at)


def test_audit_shows_active_and_historical_provenance(monkeypatch):  # UAT DL-05
    txt = _run("10_audit.py", monkeypatch)
    txt = _text(txt)
    assert "Active forecast version" in txt and "forecast-1.1 (serves the final results" in txt
    assert "Base forecast (frozen)" in txt and "forecast-1.0" in txt
    assert "Active simulation version" in txt and "sim-1.1" in txt
    assert "simulation and value sim-1.0 (EXP-7-20260930T222244-5788b2b7)" in txt
    assert "Running application build" in txt


def test_decision_room_shows_validation_message_and_writes_nothing(monkeypatch):
    from ldr.app.data import Repository

    def no_write(self, row):
        raise AssertionError("save must not be called for an invalid decision")

    monkeypatch.setattr(Repository, "validate_manager_decision", lambda self, row: ["Decided order quantity must be a finite number of at least 0."])
    monkeypatch.setattr(Repository, "save_manager_decision", no_write)
    at = _run("08_decision_room.py", monkeypatch)
    next(b for b in at.button if "Save manager decision" in b.label).click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("The decision was not saved" in e.value and "at least 0" in e.value for e in at.error)
    assert not at.success
