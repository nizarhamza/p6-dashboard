"""The MCP for Primavera P6 readers p6_dashboard relies on still exist with the expected call shape, and no tracked
file names a private project (the list stays outside the repository)."""

import inspect
import os
import subprocess

import pytest

from p6_dashboard.sources import P6

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = {
    "alive": ["con", "table", "alias"], "cols": ["con", "table"], "db_dt": ["v"], "days": ["hours", "hpd"],
    "act_from": ["con"], "project_id": ["con", "project"], "baseline_pid": ["con", "pid", "baseline"],
    "project_hpd": ["con", "pid"], "wbs_tree": ["con", "pid", "sep"], "name_sep": ["con", "pid"],
    "calendars": ["con", "only"], "measure_rows": ["con", "pid", "measure", "resource", "every_type", "role"],
    "curve_items": ["rows", "dd", "ev", "sp"], "ev_map": ["con", "pid"], "ev_pct": ["r", "ev"],
    "cum": ["items", "edges"], "value_at": ["items", "t"], "period_edges": ["lo", "hi", "period", "week_day"],
    "etc_setting": ["con", "pid"], "expense_rows": ["con", "pid"],
}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_reader_signature(name):
    params = list(inspect.signature(getattr(P6, name)).parameters)
    assert params[:len(EXPECTED[name])] == EXPECTED[name]


def test_spread_class():
    sp = inspect.signature(P6.Spread.__init__)
    assert list(sp.parameters)[1:4] == ["con", "pids", "measure"]


def test_network_and_cost_helpers():
    assert list(inspect.signature(P6.Net.__init__).parameters)[1:3] == ["con", "pid"]
    for name in ("gap", "lag_hpd"):
        assert callable(getattr(P6.Net, name))
    assert 0 < P6.gap_tol_h < 1
    assert {"remaining_cost", "pf_1", "pf_cpi", "pf_cpi_spi", "pf_custom"} <= set(P6.etc_formulas)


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
