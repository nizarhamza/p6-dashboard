"""Where the P6 data comes from: every source ends up as a read-only SQLite connection with P6's table names, the
form the dashboard module of MCP for Primavera P6 (p6mcp.core.htmldash) reads: a P6 Professional standalone
database, the product's local copy of a SQL Server or Oracle database (pmdb) or of a P6 EPPM server (working
copy), or XER files loaded into a temporary store (p6mcp.xerstore).
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import urllib.parse
from dataclasses import dataclass, field
from typing import Optional, Sequence

from p6mcp import config as _config
from p6mcp import pmdb as _pmdb
from p6mcp import xerstore as _xerstore
from p6mcp.core import state as _state
from p6mcp.eppm import store as _eppm_store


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
    # serve answers in the server's thread, one request at a time: the connection is never used by two at once
    con = sqlite3.connect(uri, uri=True, timeout=5, check_same_thread=False)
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
