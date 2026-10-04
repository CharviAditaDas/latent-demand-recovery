"""Headless render of every Streamlit page against the committed serving tables (offline backend)."""


import pytest

from ldr.utils.paths import ARTIFACTS_DIR, REPO_ROOT

PAGES = [REPO_ROOT / "app" / "streamlit" / "Home.py", *sorted((REPO_ROOT / "app" / "streamlit" / "views").glob("*.py"))]


@pytest.mark.skipif(not (ARTIFACTS_DIR / "app" / "portfolio_indicators.parquet").exists(), reason="serving tables not generated")
@pytest.mark.parametrize("page", PAGES, ids=[p.stem for p in PAGES])
def test_page_renders_without_exception(page, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("DATABASE_URL", "")  # empty -> offline artifacts backend (.env cannot override an existing key)
    at = AppTest.from_file(str(page), default_timeout=120).run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.markdown, "page must render content"
