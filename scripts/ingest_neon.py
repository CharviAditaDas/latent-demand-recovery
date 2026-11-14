"""Phase 10: apply migrations and load compact serving tables into Neon PostgreSQL.

Usage:  python scripts/ingest_neon.py                 first load into an empty database
        python scripts/ingest_neon.py --upgrade       production: one transaction, only rows that differ are written
        python scripts/ingest_neon.py --upgrade --dry-run   report what --upgrade would change, then roll back
        python scripts/ingest_neon.py --replace       truncate and reload every serving table (not atomic)

User tables (users, manager_decisions, decision_history) are never written.

Requires DATABASE_ADMIN_URL (owner role) in the environment or a git-ignored .env. The URL is never printed in full.
"""

from __future__ import annotations

import argparse

from ldr.database.connection import admin_database_url, redact
from ldr.database.ingest import ingest, table_sizes, upgrade
from ldr.database.migrate import migrate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replace", action="store_true", help="truncate serving tables (never user tables) before loading")
    ap.add_argument("--upgrade", action="store_true", help="atomic row-level upgrade of an already loaded database (recommended for production)")
    ap.add_argument("--dry-run", action="store_true", help="with --upgrade: report the changes and roll back")
    args = ap.parse_args()
    if args.upgrade and args.replace:
        raise SystemExit("--upgrade and --replace are mutually exclusive")
    if args.dry_run and not args.upgrade:
        raise SystemExit("--dry-run needs --upgrade")
    url = admin_database_url()
    if not url:
        raise SystemExit("DATABASE_ADMIN_URL (or DATABASE_URL) not set (put it in .env; never commit it).")
    print("target:", redact(url))
    print("migrations applied:", migrate(url) or "none (up to date)")
    if args.upgrade:
        print("table                         +inserted ~updated -deleted =unchanged")
        stats = upgrade(url, dry_run=args.dry_run)
        tot = {k: sum(s[k] for s in stats.values()) for k in ("inserted", "updated", "deleted", "unchanged")}
        print("rolled back (dry run):" if args.dry_run else "committed:", ", ".join(f"{v:,} {k}" for k, v in tot.items()))
    else:
        counts = ingest(url, replace=args.replace)
        print("loaded", sum(counts.values()), "rows")
    for name, rows, size in table_sizes(url):
        print(f"  {name:28s} {rows:>9,}  {size}")


if __name__ == "__main__":
    main()
