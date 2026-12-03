"""Write a dataset into the single-file HTML dashboard (template, stylesheet and script inlined)."""

from __future__ import annotations

import html
import json
from importlib import resources

_WEB = resources.files("p6_dashboard") / "web"


def _asset(name: str) -> str:
    return (_WEB / name).read_text(encoding="utf-8")


def _script_safe(text: str) -> str:
    # inside <script>, "</" could close the element and "<!--" could open a comment: escape both
    return text.replace("</", "<\\/").replace("<!--", "<\\!--")


def render(data: dict) -> str:
    """The dashboard page for one dataset, as a string."""
    page = _asset("index.html")
    title = f"{data['project']['id']} \u00b7 performance dashboard"
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # JSON is a JavaScript expression; U+2028/2029 are escaped for older parsers
    payload = _script_safe(payload).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    for key, value in (
        ("__TITLE__", html.escape(title)),
        ("/*__CSS__*/", _asset("styles.css")),
        ("/*__JS__*/", _script_safe(_asset("app.js"))),
        ('"__DATA__"', payload),  # last, so no text in the data is taken for a placeholder
    ):
        if key not in page:
            raise RuntimeError(f"template placeholder {key} missing")
        page = page.replace(key, value, 1)
    return page


def write(data: dict, path: str) -> int:
    """Write the dashboard to path; returns its size in bytes."""
    text = render(data)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return len(text.encode("utf-8"))
