"""Validate the Neon database and write artifacts/reports/neon_validation.json (contains no secrets).

Usage:  python scripts/validate_neon.py
"""

from __future__ import annotations

import json

from ldr.database.connection import admin_database_url, database_url
from ldr.database.validate import validate
from ldr.utils.paths import REPORTS_DIR


def main() -> None:
    app = database_url()
    if not app:
        raise SystemExit("DATABASE_URL (app role) not set")
    rep = validate(app, admin_database_url())
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(REPORTS_DIR / "neon_validation.json", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rep, indent=2, default=str) + "\n")
    for k, v in rep["checks"].items():
        print(f"  {'PASS' if v else 'FAIL'}  {k}")
    print("OVERALL:", "PASS" if rep["passed"] else "FAIL", "|", rep["server_version"], "| role", rep["role"], "| db", rep["database"])


if __name__ == "__main__":
    main()
