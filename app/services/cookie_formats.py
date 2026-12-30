"""Bring cookie exports of other tools to the one shape the application checks and applies.

Understands Playwright and storage-state JSON, browser-extension exports (EditThisCookie,
Cookie-Editor and tools that copy their format) and Netscape cookies.txt files.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

_SAME_SITE = {"strict": "Strict", "lax": "Lax", "none": "None", "no_restriction": "None"}
# Seconds since 1970 stay below this for thousands of years; larger values are milliseconds.
_MILLISECONDS = 100_000_000_000


def _expires(value: Any) -> Any:
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return value / 1000 if value > _MILLISECONDS else value


def _cookie(source: Dict[str, Any]) -> Dict[str, Any]:
    cookie = dict(source)
    if "expires" not in cookie:
        for key in ("expirationDate", "expiry", "expirationTime"):
            if cookie.get(key) is not None:
                cookie["expires"] = cookie[key]
                break
    if "expires" in cookie:
        cookie["expires"] = -1 if cookie["expires"] is None else _expires(cookie["expires"])
        if cookie["expires"] == 0 and not isinstance(cookie["expires"], bool):
            cookie["expires"] = -1  # Dolphin writes so what lives until the browser is closed; as a date it would be 1970
    if cookie.get("session") is True:
        # AdsPower marks every cookie so and gives its date as well: then the date is true.
        dated = cookie.get("expires")
        if isinstance(dated, bool) or not isinstance(dated, (int, float)) or dated <= 0:
            cookie["expires"] = -1
    if "sameSite" in cookie:
        value = cookie["sameSite"]
        known = _SAME_SITE.get(value.strip().lower()) if isinstance(value, str) else None
        if known is None and (value is None or str(value).strip().lower() in {"", "unspecified", "null"}):
            del cookie["sameSite"]
        elif known == "None" and cookie.get("secure") is not True:
            del cookie["sameSite"]  # browsers refuse this pair; without the mark they apply their default
        elif known:
            cookie["sameSite"] = known
    if not cookie.get("path") and "path" in cookie:
        cookie["path"] = "/"
    return cookie


def _netscape(text: str) -> List[Dict[str, Any]]:
    cookies = []
    for line in text.splitlines():
        http_only = line.startswith("#HttpOnly_")
        if http_only:
            line = line[len("#HttpOnly_"):]
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.rstrip("\r\n").split("\t")
        if len(fields) == 6:
            fields.append("")
        if len(fields) != 7:
            raise ValueError("This is neither cookies JSON nor a cookies.txt file")
        domain, _subdomains, path, secure, expires, name, value = fields
        seconds = _expires(expires)
        if isinstance(seconds, str):
            raise ValueError("This is neither cookies JSON nor a cookies.txt file")
        cookies.append({"name": name, "value": value, "domain": domain, "path": path or "/", "secure": secure.upper() == "TRUE",
                        "httpOnly": http_only, "expires": seconds if seconds > 0 else -1})
    if not cookies:
        raise ValueError("No cookies found in the text")
    return cookies


def read_cookies(text: str) -> List[Any]:
    """Cookies in Playwright's field names. Values are checked by the caller."""
    text = str(text or "").strip("\ufeff \r\n")
    try:
        data = json.loads(text)
    except ValueError:
        if text[:1] in "[{" or "\t" not in text:
            raise ValueError("Cookies must be valid JSON or a cookies.txt file") from None
        return _netscape(text)
    if isinstance(data, dict) and isinstance(data.get("cookies"), list):
        data = data["cookies"]
    if not isinstance(data, list):
        raise ValueError("Cookies must be a JSON array")
    return [_cookie(item) if isinstance(item, dict) else item for item in data]
