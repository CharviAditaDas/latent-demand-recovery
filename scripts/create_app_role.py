"""Enable login for the least-privilege app role and write its DATABASE_URL to the local .env.

Usage:  python scripts/create_app_role.py [--rotate]

Uses DATABASE_ADMIN_URL (owner). It generates a random password locally, so the password exists
only in the git-ignored .env and must be copied into Streamlit Secrets by the owner. The password
is never printed.
"""

from __future__ import annotations

import argparse
import re
import secrets

from psycopg import sql

from ldr.database.connection import admin_database_url, connect, redact
from ldr.database.migrate import migrate
from ldr.utils.paths import REPO_ROOT

ROLE = "ldr_app"
ENV = REPO_ROOT / ".env"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rotate", action="store_true", help="set a new password even if DATABASE_URL already exists")
    args = ap.parse_args()
    admin = admin_database_url()
    if not admin or "ldr_app" in admin.split("@", 1)[0]:
        raise SystemExit("DATABASE_ADMIN_URL (owner role) must be set in .env")
    env = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
    if re.search(r"^DATABASE_URL=postgresql://ldr_app:", env, re.M) and not args.rotate:
        print("DATABASE_URL for ldr_app already present; use --rotate to replace it")
        return
    migrate(admin)  # ensures 002_app_role (role + grants) is applied
    pw = secrets.token_urlsafe(32)
    with connect(admin) as conn, conn.cursor() as cur:
        cur.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(sql.Identifier(ROLE), sql.Literal(pw)))
        conn.commit()
    scheme, rest = admin.split("://", 1)
    host = rest.split("@", 1)[1]
    url = f"{scheme}://{ROLE}:{pw}@{host}"
    lines = [ln for ln in env.splitlines() if not ln.startswith("DATABASE_URL=")]
    lines.append(f"DATABASE_URL={url}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("app role ready:", redact(url))


if __name__ == "__main__":
    main()
