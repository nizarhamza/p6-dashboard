"""Write a dataset into the single-file HTML dashboard (template, stylesheet and script inlined).

A dataset over COMPRESS_OVER bytes of JSON is embedded gzip-compressed in base64 (about a seventh of its size) and
unpacked by the page with the browser's own DecompressionStream; a smaller one is embedded as plain JSON."""

from __future__ import annotations

import base64
import gzip
import html
import json
from importlib import resources
from typing import Optional

_WEB = resources.files("p6_dashboard") / "web"
COMPRESS_OVER = 200_000

# runs the app once window.P6DASH holds the dataset (a string = gzip + base64)
_LOADER = """(async () => {
  'use strict';
  if (typeof window.P6DASH === 'string') {
    if (typeof DecompressionStream !== 'function') {
      throw new Error('this browser cannot unpack the data (no DecompressionStream)');
    }
    const bin = Uint8Array.from(atob(window.P6DASH), c => c.charCodeAt(0));
    const text = await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
    window.P6DASH = JSON.parse(text);
  }
  /*__APP__*/
})().catch(e => {
  const v = document.getElementById('view');
  if (v) v.textContent = 'The dashboard could not start: ' + e.message;
  console.error(e);
});"""


def _asset(name: str) -> str:
    return (_WEB / name).read_text(encoding="utf-8")


def _script_safe(text: str) -> str:
    # inside <script>, "</" could close the element and "<!--" could open a comment: escape both
    return text.replace("</", "<\\/").replace("<!--", "<\\!--")


def render(data: dict, compress: Optional[bool] = None) -> str:
    """The dashboard page for one dataset, as a string. compress: None = when the JSON is over COMPRESS_OVER."""
    page = _asset("index.html")
    title = f"{data['project']['id']} \u00b7 performance dashboard"
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if compress or (compress is None and len(text.encode("utf-8")) > COMPRESS_OVER):
        packed = base64.b64encode(gzip.compress(text.encode("utf-8"), 9, mtime=0)).decode("ascii")
        payload = json.dumps(packed)
    else:
        # JSON is a JavaScript expression; U+2028/2029 are escaped for older parsers
        payload = _script_safe(text).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    app = _script_safe(_LOADER.replace("/*__APP__*/", _asset("app.js")))
    for key, value in (
        ("__TITLE__", html.escape(title)),
        ("/*__CSS__*/", _asset("styles.css")),
        ("/*__JS__*/", app),
        ('"__DATA__"', payload),  # last, so no text in the data is taken for a placeholder
    ):
        if key not in page:
            raise RuntimeError(f"template placeholder {key} missing")
        page = page.replace(key, value, 1)
    return page


def write(data: dict, path: str, compress: Optional[bool] = None) -> int:
    """Write the dashboard to path; returns its size in bytes."""
    text = render(data, compress)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return len(text.encode("utf-8"))
