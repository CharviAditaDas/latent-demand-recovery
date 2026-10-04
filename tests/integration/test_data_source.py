"""The app must report the data source it actually reads from and never need owner credentials."""

import pytest

from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT

HOME = REPO_ROOT / "app" / "streamlit" / "Home.py"
RUNTIME_CODE = [*(REPO_ROOT / "app").rglob("*.py"), *(REPO_ROOT / "src" / "ldr" / "app").rglob("*.py")]


def test_app_runtime_never_uses_admin_credentials():
    offenders = [p.name for p in RUNTIME_CODE if any(k in p.read_text(encoding="utf-8")
                                                     for k in ("DATABASE_ADMIN_URL", "admin_database_url"))]
    assert not offenders, offenders


def test_status_without_database_url_is_offline_fallback():
    from ldr.app.data import Repository

    repo = Repository(url="")
    assert repo.backend == "artifacts" and repo.status() == "artifacts"


def test_status_reports_unreachable_neon_instead_of_live():
    from ldr.app.data import Repository

    repo = Repository(url="postgresql://ldr_app:x@127.0.0.1:1/ldr")  # nothing listens on port 1
    assert repo.status() == "neon_unreachable"


@pytest.mark.skipif(not (ARTIFACTS_DIR / "app" / "portfolio_indicators.parquet").exists(), reason="serving tables not generated")
def test_sidebar_explains_offline_fallback(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("DATABASE_URL", "")
    at = AppTest.from_file(str(HOME), default_timeout=120).run()
    assert not at.exception, [e.message for e in at.exception]
    side = " ".join(m.value for m in at.sidebar.markdown)
    assert "Offline fallback" in side and "DATABASE_URL is not configured" in side
    assert "Live data" not in side
