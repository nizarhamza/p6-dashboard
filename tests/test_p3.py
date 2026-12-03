"""Cost, labor, resources and links of the dataset, checked against MCP for Primavera P6's own readers."""

import os

import pytest
from p6mcp.core import reporting

from p6_dashboard.extract import FIELDS, REL, build_dataset
from p6_dashboard.sources import P6, open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
XER = [os.path.join(FIX, "demo_update.xer"), os.path.join(FIX, "demo_baseline.xer")]
X = {f: i for i, f in enumerate(FIELDS)}


@pytest.fixture(scope="module")
def src():
    with open_xer(XER) as s:
        yield s


@pytest.fixture(scope="module")
def data(src):
    return build_dataset(src, "DEMO-SS225", "DEMO-SS225_BL")


def _ids(src):
    con = src.con
    pid, bid = P6.project_id(con, "DEMO-SS225"), P6.project_id(con, "DEMO-SS225_BL")
    dd = P6.db_dt(con.execute("SELECT last_recalc_date FROM PROJECT WHERE proj_id = ?", (pid,)).fetchone()[0])
    return con, pid, bid, dd


def test_cost_matches_the_product(src, data):
    con, pid, bid, dd = _ids(src)
    ref = reporting._cost_ev(con, pid, bid, dd)
    c = data["cost"]
    tot = {f: sum(a[i] for a in c["acts"] if a) for i, f in enumerate(c["fields"])}
    for mine, theirs in (("bac", "bac"), ("ev", "ev"), ("ac", "ac"), ("pv", "pv"), ("rem", "remaining"),
                         ("blbac", "baseline_bac")):
        assert tot[mine] == pytest.approx(ref[theirs], abs=0.05), mine
    assert c["technique"] == ref["eac_method"]["technique"]
    assert tot["ac"] + tot["rem"] == pytest.approx(ref["eac"], abs=0.05)  # remaining_cost technique


def test_cost_curves_add_up(data):
    c = data["cost"]
    tot = [0.0] * 4
    for cv in c["curves"]:
        for j in range(4):
            if cv and cv[j]:
                tot[j] += sum(cv[j][1:])
    acts = [a for a in c["acts"] if a]
    want = [sum(a[5] for a in acts), sum(a[1] for a in acts), sum(a[2] for a in acts), sum(a[4] for a in acts)]
    assert tot == pytest.approx(want, rel=1e-6)


def test_labor_and_resources(src, data):
    con, pid, bid, _ = _ids(src)
    q = ("SELECT SUM(tr.target_qty), SUM(COALESCE(tr.act_reg_qty, 0) + COALESCE(tr.act_ot_qty, 0)), "
         "SUM(tr.remain_qty) FROM TASKRSRC tr JOIN TASK t ON t.task_id = tr.task_id WHERE t.proj_id = ?")
    budget, actual, remain = con.execute(q, (pid,)).fetchone()
    (bl_budget,) = con.execute(q.split(",")[0] + q[q.index(" FROM"):], (bid,)).fetchone()
    lab = [a for a in data["labor"]["acts"] if a]
    assert [sum(a[i] for a in lab) for i in range(4)] == pytest.approx([bl_budget, budget, actual, remain], rel=1e-9)
    per = {}
    for ra in data["assign"]:
        for r in ra or []:
            per[data["rsrc"][r[0]][0]] = per.get(data["rsrc"][r[0]][0], 0) + r[1]
    want = dict(con.execute("SELECT r.rsrc_short_name, SUM(tr.target_qty) FROM TASKRSRC tr JOIN TASK t ON "
                            "t.task_id = tr.task_id JOIN RSRC r ON r.rsrc_id = tr.rsrc_id WHERE t.proj_id = ? "
                            "GROUP BY 1", (pid,)).fetchall())
    assert per == pytest.approx(want)
    assert len(data["rsrc"]) == len(want)


def test_links(src, data):
    con, pid, _, _ = _ids(src)
    n = con.execute("SELECT COUNT(*) FROM TASKPRED r JOIN TASK s ON s.task_id = r.task_id JOIN TASK p ON "
                    "p.task_id = r.pred_task_id WHERE s.proj_id = ? AND p.proj_id = ?", (pid, pid)).fetchone()[0]
    links = data["links"]
    assert len(links) == n
    assert {lk[2] for lk in links} <= set(REL.values())
    assert all(lk[4] in (0, 1) for lk in links)
    # every activity of the longest path but the first is driven by a link from another longest path activity
    drv = {k for k, a in enumerate(data["acts"]) if a[X["drv"]]}
    first = min(drv, key=lambda k: data["acts"][k][X["cs"]])
    driven = {lk[1] for lk in links if lk[4] and lk[0] in drv and lk[1] in drv}
    assert drv - {first} <= driven


def test_float_path_order_field(data):
    assert data["fields"][-1] == "fo"
    assert all(len(a) == len(FIELDS) for a in data["acts"])
