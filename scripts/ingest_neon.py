"""Phase 10: apply migrations and load compact serving tables into Neon PostgreSQL.

Usage:  python scripts/ingest_neon.py [--replace]

Requires DATABASE_ADMIN_URL (owner role) in the environment or a git-ignored .env. The URL is never printed in full.
"""

from __future__ import annotations

import argparse

from ldr.database.connection import admin_database_url, redact
from ldr.database.ingest import ingest, table_sizes
from ldr.database.migrate import migrate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replace", action="store_true", help="truncate serving tables (never user tables) before loading")
    args = ap.parse_args()
    url = admin_database_url()
    if not url:
        raise SystemExit("DATABASE_ADMIN_URL (or DATABASE_URL) not set (put it in .env; never commit it).")
    print("target:", redact(url))
    print("migrations applied:", migrate(url) or "none (up to date)")
    counts = ingest(url, replace=args.replace)
    print("loaded", sum(counts.values()), "rows")
    for name, rows, size in table_sizes(url):
        print(f"  {name:28s} {rows:>9,}  {size}")


if __name__ == "__main__":
    main()
