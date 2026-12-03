"""p6-dashboard command line.

    p6-dashboard list    [--db PATH | --xer FILE ...]
    p6-dashboard build   --project ID [--baseline ID] [--codes A,B]
                         [--weight auto|units|cost|duration|equal|resource:ID]
                         [--db PATH | --xer FILE ...] [--out FILE.html]
    p6-dashboard dataset (same options as build) [--out FILE.json]
    p6-dashboard serve   [--db PATH | --xer FILE ...] [--port 8765] [--no-open]

Without --db or --xer the database MCP for Primavera P6 is set to use is read (its Settings app).
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from p6mcp.core.htmldash.extract import NEAR_CRITICAL_DAYS, ExtractError, build_dataset, list_projects
from p6mcp.core.htmldash.render import write

from p6_dashboard import __version__
from p6_dashboard.sources import SourceError, open_configured, open_sqlite, open_xer


def _safe_name(project_id: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", project_id).strip(" .")
    return name or "project"


def _source(args):
    if args.db and args.xer:
        raise SourceError("Pass --db or --xer, not both.")
    if args.db:
        return open_sqlite(args.db)
    if args.xer:
        return open_xer(args.xer)
    return open_configured()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="p6-dashboard", description="Primavera P6 performance dashboards.")
    ap.add_argument("--version", action="version", version=f"p6-dashboard {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    helps = {"list": "list the projects of the source", "build": "write the HTML dashboard of a project",
             "dataset": "write the dashboard data of a project as JSON",
             "serve": "show the dashboards of the source in the browser (this PC only)"}
    for name in ("list", "build", "dataset", "serve"):
        p = sub.add_parser(name, help=helps[name])
        g = p.add_argument_group("source (default: the database MCP for Primavera P6 uses)")
        g.add_argument("--db", help="P6 SQLite database file")
        g.add_argument("--xer", nargs="+", metavar="FILE", help="XER files (the project and its baseline)")
        if name == "serve":
            p.add_argument("--port", type=int, default=8765, help="port on 127.0.0.1 (default 8765)")
            p.add_argument("--no-open", action="store_true", help="do not open the browser")
            p.add_argument("--near-days", type=float, default=NEAR_CRITICAL_DAYS, help="near critical float limit")
        elif name != "list":
            p.add_argument("--project", required=True, help="Project ID")
            p.add_argument("--baseline", help="Baseline Project ID (default: the project baseline set in P6)")
            p.add_argument("--weight", default="auto", help="auto (units, else cost), units, cost, duration, equal "
                                                                "or resource:<Resource ID>")
            p.add_argument("--codes", help="activity code types to filter on, comma separated (default: all)")
            p.add_argument("--near-days", type=float, default=NEAR_CRITICAL_DAYS, help="near critical float limit")
            p.add_argument("--out", help="JSON file (default: standard output)" if name == "dataset"
                           else "HTML file (default: <Project ID>.dashboard.html in the current folder)")
    args = ap.parse_args(argv)
    if args.cmd == "serve":
        from p6_dashboard.serve import App, serve  # the HTTP server only when asked for
        try:
            app = App(lambda: _source(args), args.near_days)
        except SourceError as e:
            print(f"p6-dashboard: {e}", file=sys.stderr)
            return 2
        try:
            return serve(app, args.port, not args.no_open)
        finally:
            app.close()
    try:
        with _source(args) as src:
            if args.cmd == "list":
                for p in list_projects(src.con):
                    print(f"{p['project']:<40} data date {p['data_date'] or '-':<20} finish {p['finish'] or '-':<20}"
                          + ("  baseline" if p["is_baseline"] else ""))
                return 0
            codes = [c.strip() for c in args.codes.split(",") if c.strip()] if args.codes else None
            src.con.execute("BEGIN")  # every figure from one snapshot, even while P6 writes to the database
            try:
                data = build_dataset(src.con, args.project, args.baseline, args.weight, codes, args.near_days,
                                     source=src.label, source_kind=src.kind, renames=src.projects,
                                     generator=f"p6-dashboard {__version__}")
            finally:
                src.con.rollback()
        if args.cmd == "build":
            out = args.out or _safe_name(data["project"]["id"]) + ".dashboard.html"
            size = write(data, out)
            print(f"{out}: {len(data['acts'])} activities, {size / 1e6:.1f} MB")
            return 0
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"{args.out}: {len(data['acts'])} activities")
        else:
            sys.stdout.write(text + "\n")
        return 0
    except (SourceError, ExtractError) as e:
        print(f"p6-dashboard: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
