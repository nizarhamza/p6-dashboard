"""Dataset of the synthetic DEMO-SS225 project, checked against MCP for Primavera P6's own figures."""

import os
import shutil

import pytest

from p6_dashboard.extract import FIELDS, UNCODED, ExtractError, build_dataset, list_projects
from p6_dashboard.sources import P6, SourceError, open_sqlite, open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
UPDATE, BASELINE = os.path.join(FIX, "demo_update.xer"), os.path.join(FIX, "demo_baseline.xer")
X = {f: i for i, f in enumerate(FIELDS)}


@pytest.fixture(scope="module")
def src():
    with open_xer([UPDATE, BASELINE]) as s:
        yield s


@pytest.fixture(scope="module")
def data(src):
    return build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL")


def test_projects_listed(src):
    names = {p["project"] for p in list_projects(src)}
    assert {"DEMO-SS225", "DEMO-SS225_BL"} <= names


def test_matches_product_summary(src, data):
    from p6mcp.core import reporting  # the product's p6_project_summary figures on the same store

    s = reporting._summary(src.con, P6.project_id(src.con, "DEMO-SS225"), "DEMO-SS225", "DEMO-SS225_BL")
    t = data["totals"]
    assert 100 * t["pv"] / t["bl_budget"] == pytest.approx(s["baseline"]["planned_units_pct_at_data_date"], abs=1e-3)
    assert t["earned"] / t["pv"] == pytest.approx(s["baseline"]["spi_units"], abs=1e-3)
    assert data["project"]["slip_wd"] == s["baseline"]["finish_variance_wd"]


def test_shape(data):
    assert data["fields"] == FIELDS
    assert len(data["acts"]) == len(data["curves"]) == 214
    assert data["baseline"]["id"] == "DEMO-SS225_BL"
    assert data["meta"]["weight"]["measure"] == "units"
    assert all(len(a) == len(FIELDS) for a in data["acts"])
    assert data["wbs"][0][2] == 0 and all(w[3] < i for i, w in enumerate(data["wbs"]))  # parents first


def test_codes(data):
    names = [c["name"] for c in data["codes"]]
    assert names == ["Discipline", "Responsible"]
    disc = data["codes"][0]["values"]
    assert disc[-1] == UNCODED and "C - Civil" in disc
    milestones = [a for a in data["acts"] if a[X["type"]] in (1, 2)]
    assert milestones and all(a[X["codes"]][0] == len(disc) - 1 for a in milestones)


def test_curves_add_up(data):
    def total(k):
        return sum(sum(c[k][1:]) for c in data["curves"] if c[k])
    t = data["totals"]
    assert total(0) == pytest.approx(t["bl_budget"], rel=1e-6)  # planned: the whole baseline budget
    assert total(1) == pytest.approx(t["earned"], rel=1e-6)  # earned: up to the data date
    assert total(2) == pytest.approx(t["budget"] - t["earned"], rel=1e-6)  # forecast: the rest
    n = len(data["months"])
    assert all(c[k] is None or c[k][0] + len(c[k]) - 1 <= n for c in data["curves"] for k in range(3))


def test_criticality_and_float(data):
    for a in data["acts"]:
        if a[X["status"]] == 2:
            assert a[X["crit"]] == 3 and a[X["tf"]] is None
        elif a[X["tf"]] is not None and a[X["tf"]] <= 0:
            assert a[X["crit"]] == 0


def test_weight_options(src):
    cost = build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", weight="cost")
    assert cost["meta"]["weight"]["measure"] == "cost" and cost["totals"]["budget"] == pytest.approx(3787660.0)
    one = build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", weight="resource:Elec")
    assert 0 < one["totals"]["budget"] < 72852
    with pytest.raises(ExtractError):
        build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", weight="resource:NOPE")
    with pytest.raises(ExtractError):
        build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", codes=["Nope"])
    with pytest.raises(ExtractError, match="duration, equal"):
        build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", weight="hours")


@pytest.mark.parametrize("weight", ["duration", "equal"])
def test_activity_weights(src, weight):
    """duration: original hours of every activity but milestones, LOE and WBS summary (the activities of
    p6_project_summary's duration %); equal: 1 per activity but LOE and WBS summary. Earned = weight x the
    activity's performance %, and the curves add up to the totals, as with units."""
    d = build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL", weight=weight)
    assert d["meta"]["weight"]["measure"] == weight and d["meta"]["weight"]["label"]
    skip = ("TT_LOE", "TT_WBS") + (("TT_Mile", "TT_FinMile") if weight == "duration" else ())
    q = "SUM(target_drtn_hr_cnt)" if weight == "duration" else "COUNT(*)"

    def expected(project):
        marks = ", ".join("?" * len(skip))
        return src.con.execute(f"SELECT {q} FROM TASK WHERE proj_id = ? AND task_type NOT IN ({marks})",
                               (P6.project_id(src.con, project), *skip)).fetchone()[0]
    t = d["totals"]
    assert t["budget"] == pytest.approx(expected("DEMO-SS225"))
    assert t["bl_budget"] == pytest.approx(expected("DEMO-SS225_BL"))
    assert sum(a[X["w"]] * a[X["pct"]] / 100 for a in d["acts"]) == pytest.approx(t["earned"], rel=1e-3)
    assert 0 < t["earned"] < t["budget"] and 0 < t["pv"] < t["bl_budget"]
    gap = abs(t["budget"] / t["bl_budget"] - 1) > 0.1
    assert gap == any(n.startswith("The baseline weighs") for n in d["meta"]["notes"])
    for a in d["acts"]:
        if a[X["type"]] in (3, 4) or (weight == "duration" and a[X["type"]] in (1, 2)):
            assert a[X["w"]] == 0

    def total(k):
        return sum(sum(c[k][1:]) for c in d["curves"] if c[k])
    assert total(0) == pytest.approx(t["bl_budget"], rel=1e-6, abs=0.01)  # increments kept to 4 decimals
    assert total(1) == pytest.approx(t["earned"], rel=1e-6, abs=0.01)
    assert total(2) == pytest.approx(t["budget"] - t["earned"], rel=1e-6, abs=0.01)


def test_sqlite_source_gives_the_same_dataset(src, data, tmp_path):
    copy = tmp_path / "demo.db"
    shutil.copy(src.files and os.path.join(src._temp, "xer_store.db"), copy)
    with open_sqlite(str(copy)) as db:
        again = build_dataset(db, "DEMO-SS225", "DEMO-SS225_BL")
    assert again["acts"] == data["acts"] and again["curves"] == data["curves"]


def test_source_errors(tmp_path):
    with pytest.raises(SourceError):
        open_sqlite(str(tmp_path / "missing.db"))
    with pytest.raises(SourceError):
        open_xer([str(tmp_path / "missing.xer")])
    bad = tmp_path / "bad.db"
    bad.write_text("not a database")
    with pytest.raises(SourceError):
        open_sqlite(str(bad))


def test_xer_store_removed_on_close():
    s = open_xer([UPDATE])
    folder = s._temp
    assert os.path.isdir(folder)
    s.close()
    assert not os.path.exists(folder)
