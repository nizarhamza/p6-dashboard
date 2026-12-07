"""The command line on the product's dashboard module: list, build and dataset on the synthetic DEMO-SS225 XER pair,
the figures against the product's own summary, and the errors."""

import base64
import gzip
import json
import os
import re
import shutil
import sqlite3

import pytest
from p6mcp.core import reporting
from p6mcp.core.db import _project_id

from p6_dashboard import __version__, cli
from p6_dashboard.sources import open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
XER = [os.path.join(FIX, "demo_update.xer"), os.path.join(FIX, "demo_baseline.xer")]


def embedded(page: str) -> dict:
    m = re.search(r"<script>window\.P6DASH = (.*?);</script>", page, re.S)
    assert m, "data script missing"
    value = json.loads(m.group(1).replace("<\\/", "</").replace("<\\!--", "<!--"))
    if isinstance(value, str):  # gzip + base64
        value = json.loads(gzip.decompress(base64.b64decode(value)).decode("utf-8"))
    return value


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    out = tmp_path_factory.mktemp("build") / "demo.html"
    assert cli.main(["build", "--xer", *XER, "--project", "DEMO-SS225", "--out", str(out)]) == 0
    return out.read_text(encoding="utf-8")


def test_build(page, capsys):
    d = embedded(page)
    assert d["project"]["id"] == "DEMO-SS225" and len(d["acts"]) == 214
    assert "<title>DEMO-SS225 · performance dashboard</title>" in page
    assert not re.search(r"""(?:src|href)\s*=\s*["']?https?:""", page, re.I)  # offline
    assert d["meta"]["generator"] == f"p6-dashboard {__version__}"
    assert d["meta"]["source"] == "demo_update.xer + demo_baseline.xer" and d["meta"]["source_kind"] == "xer"
    # the XER files carry no baseline link: the other project of the files is taken, and said so
    assert d["baseline"]["id"] == "DEMO-SS225_BL"
    assert any("other project of the XER files" in n for n in d["meta"]["notes"])


def test_figures_match_the_product(page):
    d = embedded(page)
    with open_xer(XER) as src:
        pid = _project_id(src.con, "DEMO-SS225")
        s = reporting._summary(src.con, pid, "DEMO-SS225", "DEMO-SS225_BL")
    t = d["totals"]
    assert 100 * t["pv"] / t["bl_budget"] == pytest.approx(s["baseline"]["planned_units_pct_at_data_date"], abs=1e-3)
    assert t["earned"] / t["pv"] == pytest.approx(s["baseline"]["spi_units"], abs=1e-3)
    assert d["project"]["slip_wd"] == s["baseline"]["finish_variance_wd"]
    assert len(d["acts"]) == s["activities"]["total"]


def test_options(tmp_path):
    out = tmp_path / "cost.html"
    assert cli.main(["build", "--xer", *XER, "--project", "DEMO-SS225", "--baseline", "DEMO-SS225_BL",
                     "--weight", "cost", "--codes", "Discipline", "--near-days", "5", "--out", str(out)]) == 0
    d = embedded(out.read_text(encoding="utf-8"))
    assert d["meta"]["weight"]["measure"] == "cost" and d["meta"]["near_days"] == 5
    assert [c["name"] for c in d["codes"]] == ["Discipline"]


def test_dataset_command(page, tmp_path):
    out = tmp_path / "demo.json"
    assert cli.main(["dataset", "--xer", *XER, "--project", "DEMO-SS225", "--out", str(out)]) == 0
    d = json.loads(out.read_text(encoding="utf-8"))
    built = embedded(page)
    d["meta"]["built"] = built["meta"]["built"]
    assert d == built


def test_list_command(capsys):
    assert cli.main(["list", "--xer", *XER]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(ln.startswith("DEMO-SS225 ") for ln in lines)
    assert any(ln.startswith("DEMO-SS225_BL") for ln in lines)  # an XER holds no baseline link: not marked


def test_default_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["build", "--xer", *XER, "--project", "DEMO-SS225"]) == 0
    assert (tmp_path / "DEMO-SS225.dashboard.html").is_file()
    assert cli._safe_name('A/B:C*"x"') == "A_B_C_x_"


@pytest.mark.parametrize("args, why", [
    (["--project", "NOPE"], "NOPE"),
    (["--project", "DEMO-SS225", "--weight", "hours"], "duration, equal"),
    (["--project", "DEMO-SS225", "--codes", "Nope"], "Nope"),
])
def test_errors(args, why, tmp_path, capsys):
    assert cli.main(["build", "--xer", *XER, *args, "--out", str(tmp_path / "x.html")]) == 2
    assert why in capsys.readouterr().err
    assert not (tmp_path / "x.html").exists()


def upper_case_database(path) -> None:
    """Rebuild every table of a SQLite database with its column names in upper case, as P6 declares them in a real
    database (the XER store declares them in lower case)."""
    con = sqlite3.connect(path)
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        cols = [(r[1], r[2]) for r in con.execute(f'PRAGMA table_info("{t}")')]
        con.execute(f'CREATE TABLE "{t}__up" ({", ".join(f"{c.upper()} {k}" for c, k in cols)})')
        con.execute(f'INSERT INTO "{t}__up" SELECT * FROM "{t}"')
        con.execute(f'DROP TABLE "{t}"')
        con.execute(f'ALTER TABLE "{t}__up" RENAME TO "{t}"')
    con.commit()
    con.close()


def test_build_from_a_p6_database(tmp_path):
    """A P6 database declares its columns in upper case: --db must give the dataset of the same XER files
    (0.1.0 with MCP for Primavera P6 4.3.0 refused every project of a real database: 'has no data date')."""
    db = tmp_path / "p6.db"
    with open_xer(XER) as s:
        shutil.copy(os.path.join(s._temp, "xer_store.db"), db)
    upper_case_database(db)
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM pragma_table_info('PROJECT') WHERE name = 'LAST_RECALC_DATE'"
                       ).fetchone()[0] == 1
    con.close()
    args = ["--project", "DEMO-SS225", "--baseline", "DEMO-SS225_BL"]
    assert cli.main(["dataset", "--xer", *XER, *args, "--out", str(tmp_path / "xer.json")]) == 0
    assert cli.main(["dataset", "--db", str(db), *args, "--out", str(tmp_path / "db.json")]) == 0
    from_xer, from_db = (json.loads((tmp_path / f).read_text(encoding="utf-8")) for f in ("xer.json", "db.json"))
    assert from_db["meta"]["source_kind"] == "sqlite" and len(from_db["acts"]) == 214
    for k in ("project", "baseline", "totals", "acts", "wbs", "links", "curves", "cost"):
        assert from_db.get(k) == from_xer.get(k), k


def test_db_and_xer_together(capsys):
    assert cli.main(["list", "--db", "x.db", "--xer", *XER]) == 2
    assert "not both" in capsys.readouterr().err
