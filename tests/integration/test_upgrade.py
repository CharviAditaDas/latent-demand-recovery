"""Row-level upgrade of an already loaded database (ldr.database.ingest.upgrade).

Runs only against a throwaway PostgreSQL database: set LDR_SCRATCH_DATABASE_URL (never a production URL).
The test works in its own schema with synthetic tables and drops it afterwards.
"""

import os

import polars as pl
import pytest

from ldr.database import ingest
from ldr.database.connection import connect

SCRATCH = os.environ.get("LDR_SCRATCH_DATABASE_URL")
pytestmark = pytest.mark.skipif(not SCRATCH, reason="set LDR_SCRATCH_DATABASE_URL to a throwaway PostgreSQL database")
SCHEMA = "ldr_upgrade_test"
TABLES = ("ut_parent", "ut_frozen", "ut_child")


def _write(dir_, parent, frozen, child):
    pl.DataFrame(parent, schema={"pid": pl.Int64, "label": pl.Utf8}, orient="row").write_parquet(dir_ / "ut_parent.parquet")
    pl.DataFrame(frozen, schema={"fid": pl.Int64, "value": pl.Float32}, orient="row").write_parquet(dir_ / "ut_frozen.parquet")
    pl.DataFrame(child, schema={"pid": pl.Int64, "day": pl.Int16, "value": pl.Float32}, orient="row").write_parquet(dir_ / "ut_child.parquet")


@pytest.fixture
def db(tmp_path, monkeypatch):
    with connect(SCRATCH, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
        conn.execute(f"""CREATE TABLE {SCHEMA}.ut_parent (pid bigint PRIMARY KEY, label text);
                         CREATE TABLE {SCHEMA}.ut_frozen (fid bigint PRIMARY KEY, value real);
                         CREATE TABLE {SCHEMA}.ut_child (pid bigint NOT NULL REFERENCES {SCHEMA}.ut_parent (pid), day smallint NOT NULL,
                                                         value real, PRIMARY KEY (pid, day));
                         CREATE TABLE {SCHEMA}.ut_user (id serial PRIMARY KEY, note text);
                         INSERT INTO {SCHEMA}.ut_user (note) VALUES ('kept 1'), ('kept 2'), ('kept 3')""")
    url = SCRATCH + ("&" if "?" in SCRATCH else "?") + f"options=-csearch_path%3D{SCHEMA}"
    monkeypatch.setattr(ingest, "APP", tmp_path)
    monkeypatch.setattr(ingest, "LOAD_ORDER", TABLES)
    monkeypatch.setattr(ingest, "FROZEN_TABLES", ("ut_frozen",))
    monkeypatch.setattr(ingest, "USER_TABLES", ("ut_user",))
    _write(tmp_path, [(1, "a"), (2, "b"), (3, "c")], [(1, 1.5), (2, float("nan"))], [(1, 0, 0.1), (1, 1, 0.2), (2, 0, 0.3), (3, 0, 0.4)])
    assert ingest.upgrade(url, log=lambda *_: None)["ut_child"] == {"inserted": 4, "updated": 0, "deleted": 0, "unchanged": 0}
    yield url, tmp_path
    with connect(SCRATCH, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def _rows(url, sql):
    with connect(url) as conn:
        return conn.execute(sql).fetchall()


def test_upgrade_writes_only_rows_that_differ(db):
    url, dir_ = db
    xmin_before = dict(_rows(url, "SELECT pid::text || '/' || day::text, xmin::text FROM ut_child"))
    frozen_before = _rows(url, "SELECT fid, value, xmin::text FROM ut_frozen ORDER BY fid")
    # child (1,1) changes, (2,0) disappears, (4,0) is new with its new parent 4; parent 3 loses its only child and goes too
    _write(dir_, [(1, "a"), (2, "b"), (4, "d")], [(1, 1.5), (2, float("nan"))], [(1, 0, 0.1), (1, 1, 0.9), (4, 0, 0.5)])
    stats = ingest.upgrade(url, log=lambda *_: None)
    assert stats["ut_child"] == {"inserted": 1, "updated": 1, "deleted": 2, "unchanged": 1}
    assert stats["ut_parent"] == {"inserted": 1, "updated": 0, "deleted": 1, "unchanged": 2}
    assert stats["ut_frozen"] == {"inserted": 0, "updated": 0, "deleted": 0, "unchanged": 2}
    assert _rows(url, "SELECT pid, day, value FROM ut_child ORDER BY pid, day") == [(1, 0, pytest.approx(0.1)), (1, 1, pytest.approx(0.9)), (4, 0, pytest.approx(0.5))]
    xmin_after = dict(_rows(url, "SELECT pid::text || '/' || day::text, xmin::text FROM ut_child"))
    assert xmin_after["1/0"] == xmin_before["1/0"], "an unchanged row must not be rewritten"
    assert xmin_after["1/1"] != xmin_before["1/1"]
    assert _rows(url, "SELECT fid, value, xmin::text FROM ut_frozen ORDER BY fid") == frozen_before, "frozen table must not be written"
    assert _rows(url, "SELECT note FROM ut_user ORDER BY id") == [("kept 1",), ("kept 2",), ("kept 3",)]
    again = ingest.upgrade(url, log=lambda *_: None)
    assert all(s["inserted"] == s["updated"] == s["deleted"] == 0 for s in again.values()), "a second upgrade is a no-op"


def test_upgrade_refuses_to_modify_a_frozen_table_and_rolls_everything_back(db):
    url, dir_ = db
    before = _rows(url, "SELECT * FROM ut_child ORDER BY pid, day"), _rows(url, "SELECT * FROM ut_frozen ORDER BY fid")
    _write(dir_, [(1, "a"), (2, "b"), (3, "c")], [(1, 9.9), (2, float("nan"))], [(1, 0, 7.7)])
    with pytest.raises(RuntimeError, match="frozen Phase 1-3 table would be modified"):
        ingest.upgrade(url, log=lambda *_: None)
    assert (_rows(url, "SELECT * FROM ut_child ORDER BY pid, day"), _rows(url, "SELECT * FROM ut_frozen ORDER BY fid")) == before


def test_dry_run_changes_nothing(db):
    url, dir_ = db
    before = _rows(url, "SELECT * FROM ut_child ORDER BY pid, day")
    _write(dir_, [(1, "a"), (2, "b"), (3, "c")], [(1, 1.5), (2, float("nan"))], [(1, 0, 7.7)])
    stats = ingest.upgrade(url, log=lambda *_: None, dry_run=True)
    assert stats["ut_child"] == {"inserted": 0, "updated": 1, "deleted": 3, "unchanged": 0}
    assert _rows(url, "SELECT * FROM ut_child ORDER BY pid, day") == before
