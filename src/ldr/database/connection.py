"""Database connection. Credentials come only from the environment or Streamlit secrets.

Order of precedence:
1. the ``DATABASE_URL`` environment variable (a local ``.env`` is loaded; it is git-ignored);
2. ``st.secrets["DATABASE_URL"]`` on Streamlit Community Cloud.

Nothing is ever hard-coded.
"""

from __future__ import annotations

import os

from ldr.utils.paths import _load_dotenv


def database_url() -> str | None:
    _load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    try:
        import streamlit as st

        return st.secrets.get("DATABASE_URL")  # type: ignore[no-any-return]
    except Exception:
        return None


def connect(url: str | None = None, **kw):
    import psycopg

    url = url or database_url()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured (set it in .env or Streamlit secrets).")
    return psycopg.connect(url, connect_timeout=15, **kw)


def redact(url: str) -> str:
    """Connection string without the password, for logs."""
    if "@" not in url or "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host = rest.split("@", 1)
    user = creds.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}"
