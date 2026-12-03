"""p6-dashboard serve: the dashboards of one source in the browser, from this PC only.

Python's standard library HTTP server, bound to 127.0.0.1, one request at a time (the source's SQLite connection
is used by one thread), GET only, the Host header checked (a page of another site cannot reach the server through
a DNS name pointed at 127.0.0.1), read-only source.

- `/`: the projects of the source grouped by EPS, with data date and finish (baselines and template projects left
  out).
- `/p/<Project ID>?baseline=&weight=`: the page `build` writes, with a bar (served mode only) to change the
  baseline and the weight, go back to the list, or save the page.
- `/save/<Project ID>?baseline=&weight=`: the same bytes as `build`, as a download.

A page is kept in memory per project, baseline and weight until the source files change (date or size); the
first request of one returns a "Building..." page that loads it, so a large project shows progress at once.
"""

from __future__ import annotations

import html
import os
import re
import sys
import traceback
import urllib.parse
import webbrowser
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable, Optional

from p6mcp.core.db import _alive, _cols
from p6mcp.core.htmldash.extract import NEAR_CRITICAL_DAYS, ExtractError, build_dataset
from p6mcp.core.htmldash.render import render
from p6mcp.core.wbs_codes import _eps_tree

from p6_dashboard import __version__
from p6_dashboard.sources import Source

HOST = "127.0.0.1"
PORT = 8765
CACHE_PAGES = 8  # pages kept in memory (a 3,000 activity project is about 0.6 MB)
WEIGHTS = ("auto", "units", "cost", "duration", "equal")
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
       "img-src data: blob:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")

_STYLE = """
:root{--bg:#f3f1ea;--paper:#fffdf8;--sunk:#f6f3ec;--line:#ddd7ca;--text:#1c1b19;--muted:#5b574e;--accent:#1d4e89;
--bad:#a4282c;color-scheme:light;
--font-sans:"IBM Plex Sans",ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#121212;--paper:#1a1a19;--sunk:#222220;--line:#3a3833;--text:#ece8df;
--muted:#b3ad9f;--accent:#86b4ec;--bad:#f08a86;color-scheme:dark}}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 "IBM Plex Sans",ui-sans-serif,system-ui,
-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 16px 48px}
h1{font:600 28px/1.2 "Source Serif 4",Georgia,serif;margin:0 0 4px}
h2{font:600 18px/1.3 "Source Serif 4",Georgia,serif;margin:28px 0 8px}
p.sub{color:var(--muted);margin:0 0 8px}
a{color:var(--accent)}
table{width:100%;border-collapse:collapse;background:var(--paper);border:1px solid var(--line)}
th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
td.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.err{color:var(--bad)}
.wrap{overflow-x:auto}
"""

# the served-mode bar inside a dashboard page: the page's own colors (light, dark and its theme button)
_BAR_STYLE = """
.srv-bar{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:8px 16px;background:var(--sunk);
border-bottom:1px solid var(--line);font:13px/1.4 var(--font-sans);color:var(--text)}
.srv-bar a{color:var(--accent)}
.srv-bar form{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:0}
.srv-bar label{display:flex;gap:6px;align-items:center;color:var(--muted)}
.srv-bar select,.srv-bar button{font:inherit;color:var(--text);background:var(--paper);border:1px solid var(--line);
border-radius:4px;padding:4px 8px;min-height:32px}
.srv-bar button{cursor:pointer}
.srv-bar .srv-save{margin-left:auto}
@media print{.srv-bar{display:none}}
"""


def _esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def _day(v) -> str:
    return str(v)[:10] if v else "-"


def _query(baseline: str, weight: str) -> str:
    q = {k: v for k, v in (("baseline", baseline), ("weight", weight)) if v and not (k == "weight" and v == "auto")}
    return ("?" + urllib.parse.urlencode(q)) if q else ""


def _shell(title: str, body: str, head: str = "") -> bytes:
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1.0">\n{head}'
            f"<title>{_esc(title)}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n<main>\n{body}\n</main>\n"
            "</body>\n</html>\n").encode("utf-8")


class App:
    """The state of one served source: the open source, its projects, the pages built."""

    def __init__(self, opener: Callable[[], Source], near_days: float = NEAR_CRITICAL_DAYS):
        self.opener, self.near_days = opener, near_days
        self.src: Source = opener()
        self.sig = self._signature()
        self.pages: OrderedDict = OrderedDict()

    def close(self) -> None:
        self.src.close()

    def _signature(self) -> tuple:
        out = []
        for f in self.src.files:
            try:
                st = os.stat(f)
                out.append((f, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((f, None, None))
        return tuple(out)

    def refresh(self) -> None:
        """Forget the pages built when a source file changed; an XER store is loaded again."""
        sig = self._signature()
        if sig == self.sig:
            return
        if self.src.kind == "xer":
            self.src.close()
            self.src = self.opener()
        self.sig = sig
        self.pages.clear()

    # ------------------------------------------------------------------ projects
    def projects(self) -> list[dict]:
        """Projects of the source, EPS by EPS in tree order: baselines and template projects left out (status
        WS_Template, or outside every EPS node when the source has EPS nodes; XER files hold none)."""
        con = self.src.con
        pc, wc = _cols(con, "PROJECT"), _cols(con, "PROJWBS")
        con.execute("BEGIN")
        try:
            eps = _eps_tree(con) if {"project_flag", "proj_node_flag"} <= (pc | wc) else []
            at = {n["wbs_id"]: n for n in eps}
            status = "w.status_code" if "status_code" in wc else "NULL"
            orig = "p.orig_proj_id IS NULL" if "orig_proj_id" in pc else "1=1"
            flag = "COALESCE(p.project_flag, 'Y') = 'Y'" if "project_flag" in pc else "1=1"
            rows = con.execute(
                f"SELECT p.proj_short_name AS id, w.wbs_name AS name, p.last_recalc_date AS dd, "
                f"p.scd_end_date AS finish, {status} AS status, w.parent_wbs_id AS parent FROM PROJECT p "
                "LEFT JOIN PROJWBS w ON w.proj_id = p.proj_id AND w.proj_node_flag = 'Y'" + _alive(con, "PROJWBS", "w")
                + f" WHERE {flag} AND {orig}" + _alive(con, "PROJECT", "p") + " ORDER BY p.proj_short_name").fetchall()
        finally:
            con.rollback()
        rank = {n["wbs_id"]: i for i, n in enumerate(eps)}
        out = []
        for r in rows:
            if r["status"] == "WS_Template" or (eps and r["parent"] not in at):
                continue
            e = at.get(r["parent"])
            out.append({"id": r["id"], "name": r["name"], "data_date": r["dd"], "finish": r["finish"],
                        "eps": e["path"] if e else None, "rank": rank.get(r["parent"], len(eps))})
        out.sort(key=lambda p: (p["rank"], p["id"]))
        return out

    def all_ids(self) -> list[str]:
        """Every project of the source (baselines included): the choices of the baseline list."""
        flag = "COALESCE(project_flag, 'Y') = 'Y'" if "project_flag" in _cols(self.src.con, "PROJECT") else "1=1"
        return [r[0] for r in self.src.con.execute(
            f"SELECT proj_short_name FROM PROJECT WHERE {flag}" + _alive(self.src.con, "PROJECT")
            + " ORDER BY proj_short_name")]

    # ------------------------------------------------------------------ pages
    def built(self, project: str, baseline: str, weight: str) -> Optional[tuple[str, dict]]:
        return self.pages.get((project, baseline, weight))

    def build(self, project: str, baseline: str, weight: str) -> tuple[str, dict]:
        """(page, dataset): the page `build` writes for these options (kept for the next requests)."""
        key = (project, baseline, weight)
        if key in self.pages:
            self.pages.move_to_end(key)
            return self.pages[key]
        con = self.src.con
        con.execute("BEGIN")  # every figure from one snapshot
        try:
            data = build_dataset(con, project, baseline or None, weight or "auto", None, self.near_days,
                                 source=self.src.label, source_kind=self.src.kind, renames=self.src.projects,
                                 generator=f"p6-dashboard {__version__}")
        finally:
            con.rollback()
        self.pages[key] = (render(data), {"baseline": data["baseline"] and data["baseline"]["id"],
                                          "resources": [r[0] for r in data["rsrc"] or []]})
        while len(self.pages) > CACHE_PAGES:
            self.pages.popitem(last=False)
        return self.pages[key]

    def bar(self, project: str, baseline: str, weight: str, info: Optional[dict]) -> str:
        """The served-mode bar: back to the list, baseline and weight, save."""
        used = (info or {}).get("baseline")
        options = [f'<option value=""{"" if baseline else " selected"}>Project baseline'
                   + (f" ({_esc(used)})" if used and not baseline else "") + "</option>"]
        options += [f'<option value="{_esc(p)}"{" selected" if p == baseline else ""}>{_esc(p)}</option>'
                    for p in self.all_ids() if p != project]
        weights = list(WEIGHTS) + [f"resource:{r}" for r in (info or {}).get("resources", [])]
        if weight and weight not in weights:
            weights.append(weight)
        wopts = "".join(f'<option value="{_esc(w)}"{" selected" if w == (weight or "auto") else ""}>{_esc(w)}</option>'
                        for w in weights)
        path = urllib.parse.quote(project, safe="")
        return (f'<style>{_BAR_STYLE}</style>\n<nav class="srv-bar" aria-label="Served dashboard">'
                '<a href="/">All projects</a>'
                f'<form method="get" action="/p/{path}"><label>Baseline <select name="baseline" aria-label="Baseline">'
                f'{"".join(options)}</select></label><label>Weight <select name="weight" aria-label="Weight">{wopts}'
                '</select></label><button type="submit">Apply</button></form>'
                + (f'<a class="srv-save" href="/save/{path}{_query(baseline, weight)}">Save as HTML</a>'
                   if info else "") + "</nav>\n")

    def picker(self) -> bytes:
        projects = self.projects()
        groups: OrderedDict = OrderedDict()
        for p in projects:
            groups.setdefault(p["eps"], []).append(p)
        parts = [f"<h1>P6 dashboards</h1>\n<p class=\"sub\">{_esc(self.src.label)} &middot; {len(projects)} "
                 f"project{'s' if len(projects) != 1 else ''}</p>"]
        if not projects:
            parts.append("<p>No project to show: the source holds only baselines or templates.</p>")
        for eps, rows in groups.items():
            parts.append(f"<h2>{_esc(eps or 'Projects')}</h2>\n<div class=\"wrap\"><table>\n<thead><tr><th>Project ID"
                         "</th><th>Name</th><th>Data date</th><th>Finish</th></tr></thead>\n<tbody>")
            parts += [f'<tr><td><a href="/p/{urllib.parse.quote(p["id"], safe="")}">{_esc(p["id"])}</a></td>'
                      f'<td>{_esc(p["name"])}</td><td class="num">{_day(p["data_date"])}</td>'
                      f'<td class="num">{_day(p["finish"])}</td></tr>' for p in rows]
            parts.append("</tbody></table></div>")
        parts.append(f'<p class="sub">p6-dashboard {__version__}, served from this PC only.</p>')
        return _shell("P6 dashboards", "\n".join(parts))


def building_page(project: str, target: str) -> bytes:
    return _shell(f"{project} · building", f"<h1>{_esc(project)}</h1>\n<p class=\"sub\">Building the dashboard"
                  "...</p>", head=f'<meta http-equiv="refresh" content="0;url={_esc(target)}">\n')


def error_page(title: str, message: str, bar: str = "") -> bytes:
    page = _shell(title, f"<h1>{_esc(title)}</h1>\n<p class=\"err\">{_esc(message)}</p>\n"
                  '<p><a href="/">All projects</a></p>')
    return _with_bar(page.decode("utf-8"), bar).encode("utf-8") if bar else page


def _with_bar(page: str, bar: str) -> str:
    """The page with the bar first in its body (whatever line ends the template has)."""
    return re.sub(r"<body>\r?\n?", lambda m: m.group(0) + bar, page, count=1)


def make_handler(app: App, port: int):
    allowed = {f"{HOST}:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = f"p6-dashboard/{__version__}"
        sys_version = ""

        def log_message(self, fmt, *args):  # one line per request, without the client address
            sys.stderr.write("%s\n" % (fmt % args))

        def _send(self, status: int, body: bytes, ctype: str = "text/html; charset=utf-8",
                  extra: Optional[dict] = None) -> None:
            self.send_response(status)
            for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                         "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                         "Content-Security-Policy": CSP, **(extra or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _refuse(self) -> None:
            self._send(405, error_page("Not allowed", "This server only reads: GET requests only."),
                       extra={"Allow": "GET"})

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _refuse

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            if (self.headers.get("Host") or "").lower() not in allowed:
                self._send(403, error_page("Forbidden", "Open this server at http://127.0.0.1:%d/." % port))
                return
            url = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(url.query)
            baseline = (q.get("baseline") or [""])[0].strip()
            weight = (q.get("weight") or ["auto"])[0].strip() or "auto"
            parts = url.path.split("/")
            try:
                app.refresh()
                if url.path == "/":
                    self._send(200, app.picker())
                elif len(parts) == 3 and parts[1] in ("p", "save") and parts[2]:
                    self._project(parts[1], urllib.parse.unquote(parts[2]), baseline, weight, "build" in q)
                elif url.path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon")
                else:
                    self._send(404, error_page("Not found", f"No page at {url.path}."))
            except ExtractError as e:
                project = urllib.parse.unquote(parts[2]) if len(parts) == 3 else ""
                known = project in app.all_ids()
                bar = app.bar(project, baseline, weight, None) if known else ""
                self._send(400 if known else 404, error_page(project or "Error", str(e), bar))
            except Exception as e:  # noqa: BLE001  (a page, not a dropped connection; the console has the trace)
                traceback.print_exc()
                self._send(500, error_page("Error", f"The dashboard could not be built: {e}"))

        def _project(self, route: str, project: str, baseline: str, weight: str, now: bool) -> None:
            if route == "p" and not now and app.built(project, baseline, weight) is None:
                if project not in app.all_ids():
                    raise ExtractError(f"Project not found: {project}")
                target = f"/p/{urllib.parse.quote(project, safe='')}{_query(baseline, weight)}"
                target += ("&" if "?" in target else "?") + "build=1"
                self._send(200, building_page(project, target))
                return
            page, info = app.build(project, baseline, weight)
            if route == "save":
                name = "".join(c if c.isalnum() or c in "-_." else "_" for c in project).strip(" .") or "project"
                self._send(200, page.encode("utf-8"), extra={
                    "Content-Disposition": f'attachment; filename="{name}.dashboard.html"'})
                return
            body = _with_bar(page, app.bar(project, baseline, weight, info))
            self._send(200, body.encode("utf-8"))

    return Handler


def make_server(app: App, port: int = PORT) -> HTTPServer:
    """The server, bound to 127.0.0.1 (port 0: any free port; the handler then checks the port given)."""
    srv = HTTPServer((HOST, port), make_handler(app, port))
    if port == 0:
        srv.RequestHandlerClass = make_handler(app, srv.server_address[1])
    return srv


def serve(app: App, port: int = PORT, open_browser: bool = True) -> int:
    try:
        srv = make_server(app, port)
    except OSError as e:
        print(f"p6-dashboard: cannot listen on {HOST}:{port} ({e.strerror}); pass --port with a free port.",
              file=sys.stderr)
        return 2
    url = f"http://{HOST}:{srv.server_address[1]}/"
    print(f"Serving {app.src.label} at {url} (this PC only). Ctrl+C stops.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
