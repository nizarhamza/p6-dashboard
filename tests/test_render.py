"""The single-file HTML page: placeholders filled, data embedded safely, the build command."""

import base64
import gzip
import json
import os
import re
import shutil
import subprocess

import pytest

from p6_dashboard import cli, render
from p6_dashboard.extract import build_dataset
from p6_dashboard.sources import open_xer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
XER = [os.path.join(FIX, "demo_update.xer"), os.path.join(FIX, "demo_baseline.xer")]


@pytest.fixture(scope="module")
def data():
    with open_xer(XER) as src:
        return build_dataset(src, "DEMO-SS225")


def _embedded(page: str) -> dict:
    m = re.search(r"<script>window\.P6DASH = (.*?);</script>", page, re.S)
    assert m, "data script missing"
    value = json.loads(m.group(1).replace("<\\/", "</").replace("<\\!--", "<!--"))
    if isinstance(value, str):  # gzip + base64
        value = json.loads(gzip.decompress(base64.b64decode(value)).decode("utf-8"))
    return value


def test_page_is_complete(data):
    page = render.render(data)
    for key in ("__TITLE__", "/*__CSS__*/", "/*__JS__*/", '"__DATA__"'):
        assert key not in page
    assert "<title>DEMO-SS225 · performance dashboard</title>" in page
    assert ":root{" in page and "function renderView()" in page
    assert _embedded(page) == data


def test_xer_pair_picks_the_baseline(data):
    # the XER files carry no baseline link: the other project of the files is taken, and said so
    assert data["baseline"]["id"] == "DEMO-SS225_BL"
    assert any("other project of the XER files" in n for n in data["meta"]["notes"])


def test_data_cannot_break_out_of_the_script(data):
    hostile = json.loads(json.dumps(data))
    hostile["acts"][0][hostile["fields"].index("name")] = "</script><script>alert(1)</script><!-- /*__JS__*/"
    page = render.render(hostile)
    assert page.count("</script>") == 3  # theme bootstrap, data, app, and nothing more
    assert "alert(1)</script>" not in page
    assert _embedded(page) == hostile


def test_build_command(tmp_path, capsys):
    out = tmp_path / "demo.html"
    assert cli.main(["build", "--xer", *XER, "--project", "DEMO-SS225", "--out", str(out)]) == 0
    assert "214 activities" in capsys.readouterr().out
    assert _embedded(out.read_text(encoding="utf-8"))["project"]["id"] == "DEMO-SS225"


def test_build_default_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["build", "--xer", *XER, "--project", "DEMO-SS225"]) == 0
    assert (tmp_path / "DEMO-SS225.dashboard.html").is_file()
    assert cli._safe_name('A/B:C*"x"') == "A_B_C_x_"


def test_build_unknown_project(capsys):
    assert cli.main(["build", "--xer", *XER, "--project", "NOPE"]) == 2
    assert "NOPE" in capsys.readouterr().err


def test_compressed_embedding(data):
    page = render.render(data, compress=True)
    assert re.search(r'window\.P6DASH = "[A-Za-z0-9+/=]+";', page)
    assert _embedded(page) == data
    assert len(page) < len(render.render(data, compress=False))


def test_large_datasets_are_compressed(data, monkeypatch):
    monkeypatch.setattr(render, "COMPRESS_OVER", 1000)
    assert re.search(r'window\.P6DASH = "[A-Za-z0-9+/=]+";', render.render(data))


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_page_script_parses(data, tmp_path):
    page = render.render(data)
    app = page[page.rindex("<script>") + len("<script>"):page.rindex("</script>")]
    f = tmp_path / "app.js"
    f.write_text(app, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_page_is_offline(data):
    page = render.render(data)
    assert not re.search(r"""(?:src|href)\s*=\s*["']?https?:""", page, re.I)  # no external script, style or font
    assert "fonts.googleapis" not in page
    faces = re.findall(r'@font-face\{font-family:"([^"]+)";font-style:normal;font-weight:(\d+)', page)
    assert len(faces) == sum(len(w) for _, _, w in render.FONTS) == 8
    assert page.count("src:url(data:font/woff2;base64,d09GMg") == 8  # "wOF2" magic


def test_font_files_and_licences_ship():
    fonts = os.path.join(os.path.dirname(render.__file__), "web", "fonts")
    for _, stem, weights in render.FONTS:
        for w in weights:
            with open(os.path.join(fonts, f"{stem}-latin-{w}.woff2"), "rb") as f:
                assert f.read(4) == b"wOF2"
    for name in ("LICENSE-ibm-plex.txt", "LICENSE-source-serif-4.txt"):
        with open(os.path.join(fonts, name), encoding="utf-8") as f:
            assert "SIL Open Font License" in f.read()


def test_layout_rules_for_phone_and_print():
    """The view's grid column may shrink below its content (wide tables scroll inside their own box instead of
    widening the page at phone width), and print keeps the wide layout on A3 with headings kept with what
    follows (no section forced whole onto a new page)."""
    css = open(os.path.join(os.path.dirname(render.__file__), "web", "styles.css"), encoding="utf-8").read()
    view = re.search(r"^\.view\{([^}]*)\}", css, re.M)[1]
    assert "grid-template-columns:minmax(0,1fr)" in view
    printing = css[css.index("@media print{"):]
    assert ".kpis{grid-template-columns:repeat(6,1fr)}" in printing and "break-after:avoid" in printing
    assert ".sec{break-inside:avoid}" not in printing
