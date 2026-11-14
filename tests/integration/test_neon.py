"""Live Neon integration tests. They run only when the app role DATABASE_URL is configured locally
(never in CI) and LDR_NEON_TESTS=1."""

import os

import pytest

from ldr.database.connection import admin_database_url, connect, database_url
from ldr.utils.paths import REPO_ROOT

LIVE = os.environ.get("LDR_NEON_TESTS") == "1" and bool(database_url())
pytestmark = pytest.mark.skipif(not LIVE, reason="live Neon tests disabled (set LDR_NEON_TESTS=1 with DATABASE_URL in .env)")
HOME = REPO_ROOT / "app" / "streamlit" / "Home.py"
PAGES = sorted((REPO_ROOT / "app" / "streamlit" / "views").glob("*.py"))


def test_validation_report_passes():
    from ldr.database.validate import validate

    rep = validate(database_url(), admin_database_url())
    assert rep["passed"], {k: v for k, v in rep["checks"].items() if not v}


def test_repository_reads_from_neon():
    from ldr.app.data import Repository

    repo = Repository()
    assert repo.backend == "neon"
    ss = repo.table("store_skus")
    assert len(ss) == 5000
    s, p = int(ss.store_id.iloc[0]), int(ss.product_id.iloc[0])
    assert len(repo.recovery_series(s, p)) == 97
    assert len(repo.whatif_series(s, p)) == 27  # daily policy inputs for days 70-96
    assert len(repo.forecast_series(s, p)) == 14
    assert repo.metadata()["cohort_id"] == "COH-5000-7f0b57bf"


@pytest.mark.parametrize("page", PAGES, ids=[p.stem for p in PAGES])
def test_pages_render_from_neon(page):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(page), default_timeout=180).run()
    assert not at.exception, [e.message for e in at.exception]


def test_router_reports_live_neon_backend():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(HOME), default_timeout=180).run()
    assert not at.exception, [e.message for e in at.exception]
    side = " ".join(m.value for m in at.sidebar.markdown)
    assert "Live data: Neon PostgreSQL" in side and "served through Neon PostgreSQL" in side, "sidebar must report the live Neon backend"
    assert "Offline" not in side and "unreachable" not in side


def test_repository_status_is_verified_live():
    from ldr.app.data import Repository

    assert Repository().status() == "neon"


def test_hitl_override_persists_with_history():
    """End-to-end: the Inventory Decision page saves an override through the app role. Then verify and clean up."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(HOME.parent / "views" / "08_decision_room.py"), default_timeout=180).run()
    at.radio(key="dr_choice").set_value("+10%").run()
    at.text_input[0].input("[integration test] override").run()
    save = [b for b in at.button if "Save manager decision" in b.label][0]
    save.click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Saved decision" in s.value for s in at.success)
    with connect(admin_database_url()) as conn, conn.cursor() as cur:
        cur.execute("SELECT decision_id, override_order, recommended_order, simulated_ntc FROM manager_decisions WHERE reason = %s",
                    ("[integration test] override",))
        rows = cur.fetchall()
        assert len(rows) == 1 and rows[0][1] >= 0 and rows[0][3] is not None
        did = rows[0][0]
        cur.execute("SELECT action, new_override FROM decision_history WHERE decision_id = %s", (did,))
        hist = cur.fetchall()
        assert hist == [("created", rows[0][1])]
        cur.execute("DELETE FROM decision_history WHERE decision_id = %s", (did,))  # remove the test record only
        cur.execute("DELETE FROM manager_decisions WHERE decision_id = %s", (did,))
        conn.commit()
