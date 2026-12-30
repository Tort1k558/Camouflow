"""The text file of AdsPower: many profiles in one file, "field=value" in every line, profiles divided by a line of stars.

The fields are described at help.adspower.com/docs/Bulk-Create. The same names are used by Export, Text file. Passwords and
2FA keys of accounts are left in the file: this program does not keep them for sites.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List
from urllib.parse import quote, urlsplit

FIELDS = ("acc_id", "id", "serial_number", "name", "group_name", "group", "remark", "tab", "platform", "domain", "username", "password", "fakey", "cookie", "cookies", "proxytype", "ipchecker", "proxy", "proxyurl", "proxyid",
          "ip", "countrycode", "regioncode", "citycode", "ua", "resolution", "tags")
_FIELD = re.compile(rf"^\ufeff?\s*({'|'.join(FIELDS)})\s*=(.*)$", re.IGNORECASE | re.DOTALL)
_LINE = re.compile(r"^\s*[*=_-]{5,}\s*$")
MAX_PROFILES = 2000
TYPES = {"http", "https", "socks5"}


def looks_like(head: str) -> bool:
    if head.lstrip("\ufeff \r\n")[:1] in ("[", "{"):
        return False
    found = {match[1].lower() for match in map(_FIELD.match, head.splitlines()[:200]) if match}
    return len(found) >= 2 and bool(found & {"cookie", "cookies", "proxytype", "name"})


def records(text: str) -> List[Dict[str, str]]:
    """A repeated field begins the next profile, too: the dividing line is not in every version of the file."""
    found: List[Dict[str, str]] = [{}]
    last = ""
    for line in text.splitlines():
        if _LINE.match(line):
            found.append({})
            last = ""
            continue
        match = _FIELD.match(line)
        if match:
            last = match[1].lower()
            if last in found[-1]:
                found.append({})
            found[-1][last] = match[2].strip()
        elif last in ("cookie", "cookies", "remark") and line.strip():
            found[-1][last] += "\n" + line  # cookies.txt has many lines
    return [row for row in found if row]


def proxy_of(row: Dict[str, str]) -> str:
    """As an address this program reads. ValueError when there is a proxy that cannot be moved: it is never left out silently."""
    kind, value = row.get("proxytype", "").strip().lower(), row.get("proxy", "").strip()
    if kind in ("noproxy", "") and not value and not row.get("proxyid", "").strip("0 "):
        return ""
    match = re.fullmatch(r"(\[[^\]]+\]|[^:\s]+):(\d{1,5})(?::([^:]*)(?::(.*))?)?", value)
    if (kind and kind not in TYPES) or not match:
        raise ValueError("Its proxy cannot be moved. In AdsPower change it to HTTP or SOCKS5 and export again")
    host, port, user, password = match.groups()
    login = f"{quote(user, safe='')}:{quote(password or '', safe='')}@" if user else ""
    return f"{kind or 'socks5'}://{login}{host}:{port}"


def cookies_of(row: Dict[str, str]) -> str:
    """The text for the reader of cookies. "a=1; b=2" has no site in it: then it is the one of the account."""
    text = (row.get("cookie") or row.get("cookies") or "").strip()
    if not text or text in ("[]", "{}", "null"):
        return ""
    if text[0] in "[{" and text[-1] not in "]}" or "too long" in text[:200].lower():
        raise ValueError("Its cookies did not fit into Excel. Export again and choose Text file")
    if text[0] in "[{" or "\t" in text:
        return text
    place = (row.get("platform") or row.get("domain") or "").strip()
    host = (urlsplit(place if "://" in place else "//" + place).hostname or "").removeprefix("www.")
    pairs = [part.strip().partition("=") for part in text.split(";") if "=" in part]
    if not host or "." not in host or not pairs:
        raise ValueError("Its cookies do not say for which site they are")
    return json.dumps([{"name": name.strip(), "value": value, "domain": "." + host, "path": "/", "secure": True} for name, _, value in pairs])


def name_of(row: Dict[str, str], number: int) -> str:
    for key in ("name", "username"):
        if row.get(key, "").strip():
            return row[key].strip()
    return f"AdsPower {row.get('acc_id') or row.get('serial_number') or number}"


def records_of_sheet(lines: List[List[str]]) -> List[Dict[str, str]]:
    """The same fields as columns. The heading may stand under a line of explanations."""
    for number, line in enumerate(lines[:5]):
        names = [cell.strip().lower() for cell in line]
        if len({name for name in names if name in FIELDS}) >= 2:
            found = [{name: cell.strip() for name, cell in zip(names, row) if name in FIELDS and cell.strip()} for row in lines[number + 1:]]
            return [row for row in found if row]
    raise ValueError("This is not a list of profiles from AdsPower or Dolphin")


def rows_of(found: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    if len(found) > MAX_PROFILES:
        raise ValueError(f"Choose up to {MAX_PROFILES} profiles at a time")
    rows = []
    for number, record in enumerate(found, start=1):
        row: Dict[str, Any] = {"title": name_of(record, number), "cookies": "", "proxy": "", "link": record.get("proxyurl", "").strip(), "problem": "",
                               "tag": (record.get("group") or record.get("group_name") or "").strip()[:80], "note": record.get("remark", "").strip()[:5000]}
        try:
            row["proxy"], row["cookies"] = proxy_of(record), cookies_of(record)
        except ValueError as problem:
            row["problem"] = str(problem)
        rows.append(row)
    return rows
