"""Product behaviour added at UAT closure: labels, plurals, build identity and manager-decision validation (no database)."""

import pandas as pd
import pytest

from ldr.app import ui
from ldr.app.build import build_info, build_label
from ldr.app.data import InvalidDecision, Repository, validate_manager_decision

SS = pd.DataFrame({"store_id": [1, 1, 2], "product_id": [10, 11, 10]})
GOOD = {"store_id": 1, "product_id": 10, "decision_day": 89, "cost_ratio": 1.0, "shelf_life": 3, "lead_time": 1, "pipeline": "recovered",
        "recommended_order": 2.5, "override_order": 2.75, "reason": "promo next week", "simulated_lost": 0.1, "simulated_spoilage": 0.2,
        "simulated_fill_rate": 0.9, "simulated_ntc": 0.3, "recommended_ntc": 0.35}


def test_days_singular_and_plural():  # UAT DL-01
    assert ui.days(1) == "1 day"
    assert [ui.days(n) for n in (3, 5, 7)] == ["3 days", "5 days", "7 days"]


def test_business_order_and_labels():  # UAT DL-03
    assert ui.ordered(["Medium", "High", "Low"], ui.STOCKOUT_ORDER) == ["Low", "Medium", "High"]
    assert ui.ordered(["NOT_NEEDED", "LOW", "HIGH", "MEDIUM"], list(ui.CONF_LABEL)) == ["HIGH", "MEDIUM", "LOW", "NOT_NEEDED"]
    assert ui.ordered(["LOW", "X"], list(ui.RISK_LABEL)) == ["LOW", "X"]  # unexpected values are kept, never hidden
    assert ui.CONF_LABEL["NOT_NEEDED"] == "Not needed (fully observed)"


def test_build_identity_is_non_sensitive():
    b = build_info()
    assert set(b) == {"version", "commit", "commit_short", "branch", "commit_date", "source", "started_at"}
    if b["commit"]:
        assert len(b["commit"]) == 40 and b["commit_short"] == b["commit"][:7]
    label = build_label()
    assert label.startswith("DemandLens v") and "postgres" not in label.lower() and "password" not in label.lower()


def test_valid_decision_has_no_problems():
    assert validate_manager_decision(GOOD, SS) == []
    assert validate_manager_decision({**GOOD, "reason": None}, SS) == []  # reason is optional


@pytest.mark.parametrize("change, fragment", [
    ({"override_order": -1.0}, "at least 0"),
    ({"override_order": float("nan")}, "finite"),
    ({"override_order": float("inf")}, "finite"),
    ({"override_order": None}, "Missing required"),
    ({"pipeline": "forecast"}, "'raw' or 'recovered'"),
    ({"cost_ratio": 3.0}, "Cost ratio"),
    ({"shelf_life": 2}, "Shelf life"),
    ({"lead_time": 2}, "Lead time"),
    ({"decision_day": 12}, "Decision day"),
    ({"reason": "x" * 501}, "500 characters"),
    ({"store_id": 99}, "not in the frozen cohort"),
    ({"product_id": "abc"}, "not in the frozen cohort"),
    ({"unexpected": 1}, "Unexpected field"),
])
def test_invalid_decisions_are_refused(change, fragment):
    problems = validate_manager_decision({**GOOD, **change}, SS)
    assert problems and any(fragment in p for p in problems), problems


def test_save_refuses_invalid_record_before_any_write(monkeypatch):
    repo = Repository(url="")  # offline backend: nothing could be written anyway, but validation must still run first
    monkeypatch.setattr(repo, "table", lambda name: SS)
    with pytest.raises(InvalidDecision) as e:
        repo.save_manager_decision({**GOOD, "override_order": -5})
    assert "at least 0" in str(e.value)
    assert repo.save_manager_decision(GOOD) is None  # offline: valid but not persisted
