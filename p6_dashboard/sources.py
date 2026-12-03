"""Where the P6 data comes from: the only module that imports MCP for Primavera P6 (p6mcp).

Every source ends up as a read-only SQLite connection with P6's table names, the form every p6mcp reader
works on: a P6 Professional standalone database, the product's local copy of a SQL Server or Oracle database
(pmdb) or of a P6 EPPM server (working copy), or XER files loaded into a temporary store (p6mcp.xerstore).

The product's readers used by p6_dashboard.extract are re-exported here (`P6`), so a change in the product
breaks this file only, caught by tests/test_contract.py.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import urllib.parse
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Optional, Sequence

from p6mcp import __version__ as P6MCP_VERSION  # noqa: F401  (shown in the dashboard footer)
from p6mcp import config as _config
from p6mcp import pmdb as _pmdb
from p6mcp import xerstore as _xerstore
from p6mcp.core import calendar as _calendar
from p6mcp.core import db as _db
from p6mcp.core import engine as _engine
from p6mcp.core import reporting as _reporting
from p6mcp.core import state as _state
from p6mcp.core import wbs_codes as _wbs
from p6mcp.eppm import store as _eppm_store

# The product readers extract.py relies on (private helpers of p6mcp, pinned by the dependency's tag).
P6 = SimpleNamespace(
    alive=_db._alive, cols=_db._cols, db_dt=_db._db_dt, days=_db._days, act_from=_db._act_from,
    project_id=_db._project_id, baseline_pid=_db._baseline_pid, project_hpd=_db._project_hpd,
    wbs_tree=_wbs._wbs_tree, name_sep=_wbs._name_sep, calendars=_calendar._calendars,
    measure_rows=_reporting._measure_rows, Spread=_reporting._Spread, curve_items=_reporting._curve_items,
    ev_map=_reporting._ev_map, ev_pct=_reporting._ev_pct, cum=_reporting._cum, value_at=_reporting._value_at,
    period_edges=_reporting._period_edges, etc_setting=_reporting._etc_setting, expense_rows=_reporting._expense_rows,
    etc_formulas=_reporting.ETC_FORMULAS, Net=_engine._Net, gap_tol_h=_engine.GAP_TOL_H,
)


class SourceError(RuntimeError):
    """A source that cannot be opened, with a message for the user."""


@dataclass
class Source:
    """An open read-only P6 database. projects: Project ID renames of an XER store ({xer name: Project ID})."""
    con: sqlite3.Connection
    label: str
    kind: str  # sqlite, pmdb, eppm, xer
    files: tuple[str, ...] = ()
    projects: dict[str, str] = field(default_factory=dict)
    _temp: Optional[str] = None

    def close(self) -> None:
        try:
            self.con.close()
        finally:
            if self._temp:
                shutil.rmtree(self._temp, ignore_errors=True)
                self._temp = None

    def __enter__(self) -> "Source":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _readonly(path: str) -> sqlite3.Connection:
    # The product caches the columns of each table for its one active database (p6mcp.core.state): a
    # dashboard process may open several sources, so the cache is cleared for each one. One source at a time.
    _state._cols_cache.clear()
    uri = "file:" + urllib.parse.quote(os.path.abspath(path).replace("\\", "/"), safe="/:") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    con.execute("PRAGMA query_only = ON")
    con.row_factory = sqlite3.Row
    return con


def open_sqlite(path: str, kind: str = "sqlite") -> Source:
    """A P6 SQLite database file (standalone, or a product copy), opened read only."""
    if not os.path.isfile(path):
        raise SourceError(f"Database not found: {path}")
    try:
        con = _readonly(path)
        con.execute("SELECT 1 FROM PROJECT LIMIT 1").fetchall()
    except sqlite3.DatabaseError as e:
        raise SourceError(f"{path} is not a readable P6 database: {e}") from None
    return Source(con, os.path.basename(path), kind, (os.path.abspath(path),))


def open_xer(paths: Sequence[str]) -> Source:
    """XER files (an update and its baseline, or several updates) loaded into a temporary SQLite store with the
    product's XER reader. The store is removed on close."""
    if not paths:
        raise SourceError("No XER file given.")
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        raise SourceError(f"XER file not found: {missing[0]}")
    tmp = tempfile.mkdtemp(prefix="p6dash_")
    try:
        dest = os.path.join(tmp, "xer_store.db")
        manifest = _xerstore.build([os.path.abspath(p) for p in paths], dest)
        src = open_sqlite(dest, "xer")
    except BaseException as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if isinstance(e, (_xerstore.XerStoreError, ValueError, OSError)):
            raise SourceError(str(e)) from None
        raise
    src._temp = tmp
    src.files = tuple(os.path.abspath(p) for p in paths)
    src.label = " + ".join(os.path.basename(p) for p in paths)
    src.projects = {p["xer"]: p["project_id"] for f in manifest["files"] for p in f["projects"]}
    return src


def open_configured() -> Source:
    """The database MCP for Primavera P6 is set to use (its Settings app): standalone database, the local copy of
    a SQL Server / Oracle database or of a P6 EPPM server, or its XER files."""
    st = _config.load()
    if st.pmdb:
        path = _pmdb.store_path(st.pmdb)
        if not os.path.isfile(path):
            raise SourceError(f"The SQL Server / Oracle profile {st.pmdb!r} has no local copy yet: refresh it in "
                              "MCP for Primavera P6 first (p6_pmdb_refresh).")
        return open_sqlite(path, "pmdb")
    if st.eppm:
        path = _eppm_store.store_path(st.eppm)
        if not os.path.isfile(path):
            raise SourceError(f"The P6 EPPM profile {st.eppm!r} has no working copy yet: pull the projects in MCP "
                              "for Primavera P6 first (p6_eppm_pull).")
        return open_sqlite(path, "eppm")
    if st.xer_files:
        return open_xer(st.xer_files)
    if st.db_path:
        return open_sqlite(st.db_path)
    raise SourceError(st.db_problem or "MCP for Primavera P6 has no database selected.")
