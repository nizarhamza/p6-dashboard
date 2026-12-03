"""The MCP for Primavera P6 functions p6-dashboard calls still exist with the expected call shape, and no tracked
file names a private project (the list stays outside the repository)."""

import inspect
import os
import subprocess

import pytest
from p6mcp import config, pmdb, xerstore
from p6mcp.core.htmldash import extract, render
from p6mcp.eppm import store as eppm_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = {
    extract.build_dataset: ["con", "project", "baseline", "weight", "codes", "near_days", "source", "source_kind",
                            "renames", "generator"],
    extract.list_projects: ["con"],
    render.write: ["data", "path", "compress"],
    xerstore.build: ["paths", "dest"],
    pmdb.store_path: ["profile_name"],
    eppm_store.store_path: ["profile_name"],
}


@pytest.mark.parametrize("fn", list(EXPECTED), ids=lambda f: f"{f.__module__}.{f.__name__}")
def test_product_signature(fn):
    params = list(inspect.signature(fn).parameters)
    assert params[:len(EXPECTED[fn])] == EXPECTED[fn]


def test_product_names():
    assert issubclass(extract.ExtractError, ValueError) and extract.NEAR_CRITICAL_DAYS > 0
    assert issubclass(xerstore.XerStoreError, Exception)
    fields = set(inspect.signature(config.Settings).parameters)  # what open_configured reads from config.load()
    assert {"db_path", "db_problem", "xer_files", "eppm", "pmdb"} <= fields


def test_no_private_names():
    """P6DASH_FORBIDDEN: a file outside the repository with one forbidden word per line (real project and client
    names); skipped when it is not set (CI has no such list)."""
    path = os.environ.get("P6DASH_FORBIDDEN")
    if not path:
        pytest.skip("P6DASH_FORBIDDEN not set")
    words = [w.strip().lower() for w in open(path, encoding="utf-8") if w.strip() and not w.startswith("#")]
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split()
    hits = []
    for f in files:
        try:
            text = open(os.path.join(ROOT, f), encoding="utf-8", errors="ignore").read().lower()
        except OSError:
            continue
        hits += [f"{f}: {w}" for w in words if w in text]
    assert not hits, hits
