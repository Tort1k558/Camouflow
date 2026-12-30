"""The table of Dolphin Anty for creating many profiles: Profile name, Cookie, Proxy type, Proxy, User Agent, Notes.

The columns are those of Import-template-dolphin{anty}.xlsx from docs.dolphin-anty.com. The User-Agent is not taken: every profile
gets a fingerprint of its own here. Lines of a note with passwords stay in the file, as with the lists of AdsPower.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List
from urllib.parse import quote

from app.services.adspower_file import MAX_PROFILES

PROXY = "Its proxy cannot be moved. Write its type, http or socks5, and an address like host:port:login:password"
_COLUMNS = {"profile name": "name", "cookie": "cookie", "cookies": "cookie", "proxy type": "kind", "proxy": "proxy", "notes": "note"}
_SECRET = re.compile(r"password|2fa|\bpass\b|парол", re.IGNORECASE)


def _heading(line: List[str]) -> Dict[int, str]:
    found = {number: _COLUMNS[cell.strip().lower()] for number, cell in enumerate(line) if cell.strip().lower() in _COLUMNS}
    return found if {"name", "cookie"} <= set(found.values()) else {}


def is_list(lines: List[List[str]]) -> bool:
    return any(_heading(line) for line in lines[:5])


def proxy_of(kind: str, value: str) -> str:
    """host:port, host:port:login:password or login:password@host:port, as their template says."""
    kind, value = kind.strip().lower(), value.strip()
    if not value:
        return ""
    if "://" in value:
        kind, _, value = value.partition("://")
    login, _, place = value.rpartition("@")
    match = re.fullmatch(r"([^:\s]+):(\d{1,5})(?::([^:]*)(?::(.*))?)?", place)
    if kind not in ("http", "https", "socks5") or not match or (login and match[3]):
        raise ValueError(PROXY)
    user, _, password = login.partition(":") if login else (match[3] or "", ":", match[4] or "")
    return f"{kind}://" + (f"{quote(user, safe='')}:{quote(password, safe='')}@" if user else "") + f"{match[1]}:{match[2]}"


def cookies_of(text: str) -> str:
    """Their own example has every quotation mark doubled, as in a CSV file."""
    text = text.strip()
    if text in ("", "[]", "{}"):
        return ""
    if text[0] in "[{":
        try:
            json.loads(text)
        except ValueError:
            return text.replace('""', '"')
    return text


def rows_of(lines: List[List[str]]) -> List[Dict[str, Any]]:
    start, columns = next((number, _heading(line)) for number, line in enumerate(lines[:5]) if _heading(line))
    records = []
    for line in lines[start + 1:]:
        record = {name: line[number].strip() if number < len(line) else "" for number, name in columns.items()}
        if any(record.values()) and not (record["name"].startswith("Example.") or record["name"].endswith("(example)")):
            records.append(record)
    if len(records) > MAX_PROFILES:
        raise ValueError(f"Choose up to {MAX_PROFILES} profiles at a time")
    rows = []
    for number, record in enumerate(records, start=1):
        note = "\n".join(part for part in record.get("note", "").splitlines() if not _SECRET.search(part)).strip()
        row: Dict[str, Any] = {"title": record["name"] or f"Dolphin {number}", "cookies": "", "proxy": "", "link": "", "problem": "", "tag": "", "note": note[:5000]}
        try:
            row["proxy"], row["cookies"] = proxy_of(record.get("kind", ""), record.get("proxy", "")), cookies_of(record["cookie"])
        except ValueError as problem:
            row["problem"] = str(problem)
        rows.append(row)
    return rows
