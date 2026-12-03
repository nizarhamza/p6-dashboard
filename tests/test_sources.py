"""Opening the sources: XER files loaded into a temporary store (removed on close), a SQLite database read only,
and the errors a user sees."""

import os
import shutil
import sqlite3

import pytest
from p6mcp.core.htmldash.extract import list_projects

from p6_dashboard.sources import SourceError, open_sqlite, open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
UPDATE, BASELINE = os.path.join(FIX, "demo_update.xer"), os.path.join(FIX, "demo_baseline.xer")


def test_xer_pair():
    with open_xer([UPDATE, BASELINE]) as s:
        assert s.kind == "xer" and s.label == "demo_update.xer + demo_baseline.xer"
        assert s.files == (os.path.abspath(UPDATE), os.path.abspath(BASELINE))
        assert {"DEMO-SS225", "DEMO-SS225_BL"} <= {p["project"] for p in list_projects(s.con)}
        assert set(s.projects) == {"DEMO-SS225", "DEMO-SS225_BL"}


def test_sqlite_is_read_only(tmp_path):
    with open_xer([UPDATE]) as s:
        copy = tmp_path / "demo.db"
        shutil.copy(os.path.join(s._temp, "xer_store.db"), copy)
    with open_sqlite(str(copy)) as db:
        assert db.kind == "sqlite" and db.label == "demo.db"
        assert db.con.execute("SELECT COUNT(*) FROM TASK").fetchone()[0] == 214
        with pytest.raises(sqlite3.OperationalError):
            db.con.execute("DELETE FROM TASK")


def test_source_errors(tmp_path):
    with pytest.raises(SourceError, match="not found"):
        open_sqlite(str(tmp_path / "missing.db"))
    with pytest.raises(SourceError, match="not found"):
        open_xer([str(tmp_path / "missing.xer")])
    with pytest.raises(SourceError, match="No XER"):
        open_xer([])
    bad = tmp_path / "bad.db"
    bad.write_text("not a database")
    with pytest.raises(SourceError, match="not a readable P6 database"):
        open_sqlite(str(bad))


def test_xer_store_removed_on_close():
    s = open_xer([UPDATE])
    folder = s._temp
    assert os.path.isdir(folder)
    s.close()
    assert not os.path.exists(folder)
