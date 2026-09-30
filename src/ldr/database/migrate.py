"""Apply SQL migrations in db/migrations in order (idempotent; tracked in schema_migrations)."""

from __future__ import annotations

from ldr.database.connection import connect
from ldr.utils.paths import REPO_ROOT

MIGRATIONS = REPO_ROOT / "db" / "migrations"


def pending(conn) -> list:
    with conn.cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        cur.execute("SELECT version FROM schema_migrations")
        done = {r[0] for r in cur.fetchall()}
    return [p for p in sorted(MIGRATIONS.glob("*.sql")) if p.stem not in done]


def migrate(url: str | None = None) -> list[str]:
    applied = []
    with connect(url) as conn:
        for path in pending(conn):
            with conn.cursor() as cur:
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute("INSERT INTO schema_migrations (version) VALUES (%s) ON CONFLICT DO NOTHING", (path.stem,))
            conn.commit()
            applied.append(path.stem)
    return applied


if __name__ == "__main__":
    print("applied:", migrate() or "nothing (up to date)")
