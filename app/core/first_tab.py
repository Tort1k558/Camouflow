"""What a person sees in the empty first tab: which profile this is, and which address sites will see.

It is written into about:blank. So there is no request, no entry in the history and nothing a site could notice; the first
site that is opened replaces it.
"""

from __future__ import annotations

from html import escape
from typing import Dict

_STYLE = ("body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#f5f5ef;color:#1a211c;"
          "font:16px/1.5 system-ui,'Segoe UI',sans-serif}main{width:min(560px,86vw)}h1{font-size:34px;font-weight:600;line-height:1.2;margin:0 0 6px;overflow-wrap:anywhere}"
          "p{margin:0 0 10px;color:#59635b}dl{display:grid;grid-template-columns:max-content 1fr;gap:8px 22px;margin:26px 0;padding:20px 22px;background:#fff;border:1px solid #dfe2d8;border-radius:12px}"
          "dt{color:#6d766f}dd{margin:0;font-weight:600;overflow-wrap:anywhere}")
SCRIPT = "([title, style, body]) => { document.title = title; const sheet = document.createElement('style'); sheet.textContent = style; document.head.append(sheet); document.body.innerHTML = body; }"


def body(name: str, browser: str, proxied: bool, address: str, words: Dict[str, str]) -> str:
    rows = [(words["browser"], browser), (words["proxy"], words["on"] if proxied else words["off"])]
    if address:
        rows.append((words["address"], address))
    table = "".join(f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>" for label, value in rows)
    return f"<main><p>{escape(words['profile'])}</p><h1>{escape(name)}</h1><dl>{table}</dl><p>{escape(words['next'])}</p></main>"


async def show(page, name: str, browser: str, proxied: bool, address: str, words: Dict[str, str]) -> None:
    if page.url in ("", "about:blank"):
        await page.evaluate(SCRIPT, [name, _STYLE, body(name, browser, proxied, address, words)])
