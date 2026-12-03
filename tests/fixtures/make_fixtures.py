"""Write the synthetic test fixtures demo_update.xer and demo_baseline.xer.

Source: the synthetic DEMO-SS225 project (a 225/63 kV GIS substation, 214 activities, no real data) exported
as an update XER and a baseline XER, dates computed with the CPM engine of MCP for Primavera P6. This script
adds two activity code types the dashboard filters on, derived from the WBS:

  Discipline   Civil, Electrical, Protection and Control, Management (milestones left uncoded)
  Responsible  who carries the activity (engineering, procurement, subcontractors, commissioning team...)

    python tests/fixtures/make_fixtures.py <DEMO-SS225.xer> <DEMO-SS225_BL.xer>
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TYPE_IDS = {"Discipline": 9001, "Responsible": 9002}
DISCIPLINE = {"CIV": "Civil", "SITE": "Civil", "FDN": "Civil", "BLD": "Civil", "PRI": "Electrical", "HV": "Electrical",
              "MV": "Electrical", "EM": "Electrical", "CBL": "Electrical", "SEC": "Protection and Control",
              "PM": "Management"}
RESPONSIBLE = {"ENG": "Engineering team", "PRC": "Procurement", "COM": "Commissioning team", "PM": "Project management"}
CON_RESP = {"Civil": "Civil subcontractor", "Electrical": "Electromechanical subcontractor",
            "Protection and Control": "Electromechanical subcontractor"}


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().split("\r\n")
    tables, cur, fields = {}, None, None
    for line in lines:
        p = line.split("\t")
        if p[0] == "%T":
            cur = p[1]
            tables[cur] = []
        elif p[0] == "%F":
            fields = p[1:]
        elif p[0] == "%R":
            tables[cur].append(dict(zip(fields, p[1:], strict=False)))
    return lines, tables


def codes_of(tables):
    wbs = {w["wbs_id"]: w for w in tables["PROJWBS"]}

    def chain(wid):
        out = []
        while wid in wbs:
            out.append(wbs[wid]["wbs_short_name"])
            wid = wbs[wid]["parent_wbs_id"]
        return out[::-1][1:]  # without the project node

    out = {}
    for t in tables["TASK"]:
        c = chain(t["wbs_id"])
        if not c or c[0] == "MS":
            continue
        disc = next((DISCIPLINE[s] for s in reversed(c) if s in DISCIPLINE), None)
        if c[0] == "COM":
            disc = disc or "Electrical"
        resp = CON_RESP.get(disc, "Civil subcontractor") if c[0] == "CON" else RESPONSIBLE.get(c[0])
        out[t["task_id"]] = {"Discipline": disc, "Responsible": resp}
    return out


def write(src, dest):
    lines, tables = read(src)
    proj_id = tables["PROJECT"][0]["proj_id"]
    of_task = codes_of(tables)
    values = {n: sorted({c[n] for c in of_task.values() if c[n]}) for n in TYPE_IDS}
    vid = {}
    out = ["%T\tACTVTYPE",
           "%F\tactv_code_type_id\tactv_short_len\tseq_num\tactv_code_type\tproj_id\twbs_id\tactv_code_type_scope"]
    for k, (n, tid) in enumerate(TYPE_IDS.items()):
        out.append(f"%R\t{tid}\t20\t{(k + 1) * 10}\t{n}\t{proj_id}\t\tAS_Project")
    out += ["%T\tACTVCODE",
            "%F\tactv_code_id\tparent_actv_code_id\tactv_code_type_id\tactv_code_name\tshort_name\tseq_num\tcolor"]
    n_id = 9100
    for n, tid in TYPE_IDS.items():
        for k, v in enumerate(values[n]):
            n_id += 1
            vid[(n, v)] = n_id
            short = "".join(w[0] for w in v.split() if w[0].isalpha()).upper()[:6]
            out.append(f"%R\t{n_id}\t\t{tid}\t{v}\t{short}\t{(k + 1) * 10}\t")
    out += ["%T\tTASKACTV", "%F\ttask_id\tactv_code_type_id\tactv_code_id\tproj_id"]
    for task_id, c in of_task.items():
        for n, tid in TYPE_IDS.items():
            if c[n]:
                out.append(f"%R\t{task_id}\t{tid}\t{vid[(n, c[n])]}\t{proj_id}")
    end = lines.index("%E")
    with open(dest, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines[:end] + out + lines[end:]))
    print(f"{dest}: {len(of_task)} coded activities, " + ", ".join(f"{n} {len(v)} values" for n, v in values.items()))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    write(sys.argv[1], os.path.join(HERE, "demo_update.xer"))
    write(sys.argv[2], os.path.join(HERE, "demo_baseline.xer"))
