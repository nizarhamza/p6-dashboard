"""p6-dashboard serve: a real server on a free port of 127.0.0.1 in a thread, on copies of the synthetic XER pair.
Routes, the Host check, GET only, the picker, the "Building..." step, the bar, the saved file against build's and
the cache dropped when a source file changes."""

import http.client
import json
import os
import re
import shutil
import socket
import threading

import pytest

from p6_dashboard import cli
from p6_dashboard.serve import App, make_server
from p6_dashboard.sources import open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def without_data(page: str) -> str:
    """The page with its dataset left out (the build time differs from one build to the next)."""
    return re.sub(r"<script>window\.P6DASH = .*?;</script>", "", page, flags=re.S)


def data_of(page: str) -> dict:
    d = json.loads(re.search(r"<script>window\.P6DASH = (.*?);</script>", page, re.S)[1]
                   .replace("<\\/", "</").replace("<\\!--", "<!--"))
    d["meta"].pop("built")
    return d


@pytest.fixture(scope="module")
def xers(tmp_path_factory):
    folder = tmp_path_factory.mktemp("xer")
    out = []
    for name in ("demo_update.xer", "demo_baseline.xer"):
        shutil.copy(os.path.join(FIX, name), folder / name)
        out.append(str(folder / name))
    return out


@pytest.fixture(scope="module")
def server(xers):
    app = App(lambda: open_xer(xers))
    srv = make_server(app, 0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield app, port
    srv.shutdown()
    srv.server_close()
    app.close()


def get(port, path, host=None, method="GET"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    c.request(method, path, headers={"Host": f"127.0.0.1:{port}" if host is None else host})
    r = c.getresponse()
    body = r.read().decode("utf-8")
    c.close()
    return r, body


def test_picker(server):
    _, port = server
    r, body = get(port, "/")
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/html")
    assert '<a href="/p/DEMO-SS225">DEMO-SS225</a>' in body
    assert "demo_update.xer + demo_baseline.xer" in body and "2 projects" in body
    assert "default-src 'none'" in r.getheader("Content-Security-Policy")
    assert r.getheader("X-Content-Type-Options") == "nosniff" and r.getheader("Cache-Control") == "no-store"


def test_host_check_and_methods(server):
    _, port = server
    assert get(port, "/", host=f"localhost:{port}")[0].status == 200
    for host in (f"evil.example:{port}", "127.0.0.1", f"127.0.0.1:{port + 1}", ""):
        assert get(port, "/", host=host)[0].status == 403
    r, _ = get(port, "/p/DEMO-SS225", method="POST")
    assert r.status == 405 and r.getheader("Allow") == "GET"
    assert get(port, "/nothing/here")[0].status == 404
    assert get(port, "/p/NOPE")[0].status == 404


def test_building_then_page_with_bar(server):
    app, port = server
    app.pages.clear()
    r, body = get(port, "/p/DEMO-SS225?weight=duration")
    assert r.status == 200 and "Building the dashboard" in body
    target = re.search(r'content="0;url=([^"]+)"', body)[1]
    assert target == "/p/DEMO-SS225?weight=duration&amp;build=1"
    r, page = get(port, target.replace("&amp;", "&"))
    assert r.status == 200 and page.count('<nav class="srv-bar"') == 1
    assert '<option value="duration" selected>' in page and 'href="/save/DEMO-SS225?weight=duration"' in page
    assert "Project baseline (DEMO-SS225_BL)" in page  # the XER pair: the other project is the baseline
    assert data_of(page)["meta"]["weight"]["measure"] == "duration"
    r, again = get(port, "/p/DEMO-SS225?weight=duration")  # kept: no building step
    assert r.status == 200 and '<nav class="srv-bar"' in again


def test_save_equals_build(server, xers, tmp_path):
    _, port = server
    r, saved = get(port, "/save/DEMO-SS225?baseline=DEMO-SS225_BL")
    assert r.status == 200
    assert r.getheader("Content-Disposition") == 'attachment; filename="DEMO-SS225.dashboard.html"'
    assert "srv-bar" not in saved
    out = tmp_path / "built.html"
    assert cli.main(["build", "--xer", *xers, "--project", "DEMO-SS225", "--baseline", "DEMO-SS225_BL",
                     "--out", str(out)]) == 0
    built = out.read_text(encoding="utf-8")
    assert without_data(saved) == without_data(built) and data_of(saved) == data_of(built)


def test_errors_keep_the_bar(server):
    _, port = server
    r, body = get(port, "/p/DEMO-SS225?weight=hours&build=1")
    assert r.status == 400 and "duration, equal" in body and '<nav class="srv-bar"' in body
    assert '<option value="hours" selected>' in body  # the bar shows what was asked, to change it
    assert "Save as HTML" not in body  # nothing to save


def test_cache_dropped_when_a_file_changes(server, xers):
    app, port = server
    get(port, "/p/DEMO-SS225?build=1")
    assert app.pages
    st = os.stat(xers[0])
    os.utime(xers[0], ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
    r, body = get(port, "/p/DEMO-SS225")
    assert r.status == 200 and "Building the dashboard" in body and not app.pages


def test_port_in_use(xers, capsys):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        assert cli.main(["serve", "--xer", *xers, "--port", str(port), "--no-open"]) == 2
    assert "cannot listen" in capsys.readouterr().err
