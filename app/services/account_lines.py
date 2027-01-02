"""What the columns of a pasted list of accounts are: sellers never write it, and nobody should have to describe it."""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
from collections import Counter
from typing import Any, Dict, List, Tuple

from app.services.cookie_formats import read_cookies
from app.services.proxy_text import proxy_fields, proxy_line

DIVIDERS = ("\t", ";", "|", ",", ":")
_EMAIL = re.compile(r"[^\s@;|]+@[^\s@;|]+\.[A-Za-z]{2,}")
_KEY = re.compile(r"(?=[A-Z2-7 ]*[A-Z])[A-Z2-7]{4}(?: ?[A-Z2-7]{4}){3,15}|[A-Z2-7]{16,64}|(?=[a-z2-7 ]*[a-z])[a-z2-7]{4}(?: [a-z2-7]{4}){3,15}")
_LINK = re.compile(r"https?://\S+")
_PLACE = re.compile(r"https?://")
_CODED = re.compile(r"(?<![A-Za-z0-9+/])W3si[A-Za-z0-9+/]{20,}={0,2}")  # [{" in base64
_NUMBER = re.compile(r"\d{1,4}[.)]\s+")
_IP = r"(?:\d{1,3}\.){3}\d{1,3}"
_PROXIES = (  # at the end of a line, after the account
    re.compile(r"[\t;|,: ]((?:https?|socks[45])://[^\s/;|,]+)$", re.I),
    re.compile(r"[\t;|,: ]([^\s:@;|,]+:[^\s:@;|,]+@[\w.-]+:\d{2,5})$"),
    re.compile(rf"[\t;|,: ]({_IP}([:;|,\t])\d{{2,5}}(?:\2[^\s:;|,]+\2[^\s:;|,]+)?)$"),
    re.compile(r"[\t;|,]((?:[\w-]+\.)+[a-z][\w-]+:\d{2,5}(?::[^\s:;|,]+:[^\s:;|,]+)?)$", re.I))
_SOMEWHERE = re.compile(rf"(?<![\d.]){_IP}[:;|,\t]\d{{2,5}}(?!\d)")
_TITLES = set("""name login user username account email e-mail mail password pass phone proxy 2fa totp secret note notes cookies recovery
имя логин аккаунт пользователь почта емейл пароль телефон номер прокси секрет заметка заметки примечание резервная""".split())


def _proxy(line: str) -> Tuple[str, str]:
    """The line without the proxy that ends it, and that proxy."""
    for kind in _PROXIES:
        found = kind.search(line)
        value = proxy_line(found[1]) if found else ""
        if value and found.start():
            return line[:found.start()].rstrip(), value
    return line, ""


def _cookies(line: str) -> Tuple[str, str]:
    """The line without the cookies inside it, and those: a JSON list as it is or in base64."""
    start, text = line.find('[{"'), ""
    if start >= 0:
        try:
            end = json.JSONDecoder().raw_decode(line, start)[1]
        except ValueError:
            return line, ""
        text = line[start:end]
    else:
        found = _CODED.search(line)
        if not found:
            return line, ""
        start, end = found.span()
        try:
            coded = found[0].rstrip("=")
            text = base64.b64decode(coded + "=" * (-len(coded) % 4)).decode("utf-8")
            json.loads(text)
        except (binascii.Error, ValueError):
            return line, ""
    before, after = line[:start].rstrip("\t;|,: "), line[end:].lstrip("\t;|,: ")
    divider = next((letter for letter in line[:start][::-1] + line[end:] if letter in "\t;|,:"), "")
    return before + divider + after if before and after else before or after, text


def alive(text: str) -> bool:
    """Is there anything in these cookies that a browser would still take?"""
    try:
        return any(not 0 <= float(cookie.get("expires", -1)) <= time.time() for cookie in read_cookies(text) if cookie.get("name") and cookie.get("domain"))
    except (ValueError, TypeError, AttributeError):
        return False


def rows(text: str) -> List[Tuple[int, str, str, str, str]]:
    """Every account: number of its line, the line as it was, the account without its number, cookies and proxy, the proxy, the cookies."""
    lines = [(number, line.strip()) for number, line in enumerate(str(text or "").splitlines(), start=1) if line.strip()]
    if len(lines) > 1:
        titles = [cell.strip().lower() for cell in re.split(r"[\t;|,:]", lines[0][1])]
        if all(title.split(" ")[0] in _TITLES for title in titles):
            lines = lines[1:]
    numbered = sum(bool(_NUMBER.match(line)) for _, line in lines) * 2 > len(lines)
    accounts = []
    for number, line in lines:
        left, cookies = _cookies(_NUMBER.sub("", line, count=1) if numbered and _NUMBER.match(line) else line)
        accounts.append((number, line, *_proxy(left), cookies))
    return accounts


def _cells(line: str, divider: str) -> List[str]:
    if divider == ":":  # an address has colons of its own
        line = _PLACE.sub(lambda found: found[0].replace(":", "\0"), line)
    return [cell.strip().replace("\0", ":") for cell in line.split(divider)]


def _share(cells: List[str], kind: "re.Pattern[str]") -> float:
    filled = [cell for cell in cells if cell]
    return sum(bool(kind.fullmatch(cell)) for cell in filled) / len(filled) if filled else 0.0


def read(text: str) -> Dict[str, Any]:
    """The order of the data as a template, its columns by name, how many lines there are and which do not fit. No template: not understood."""
    accounts = rows(text)
    addresses = Counter((fields["proxy_host"].lower(), fields["proxy_port"], fields["proxy_user"]) for fields in (proxy_fields(proxy) for *_, proxy, _ in accounts if proxy))
    lines = [(number, line) for number, _, line, _, _ in accounts]
    result: Dict[str, Any] = {"template": "", "columns": [], "count": len(lines), "wrong": [], "proxies": sum(bool(proxy) for *_, proxy, _ in accounts),
                              "signins": sum(alive(cookies) for *_, cookies in accounts if cookies), "dead": sum(not alive(cookies) for *_, cookies in accounts if cookies),
                              "shared": sum(times for times in addresses.values() if times > 1),
                              "lost": sum(bool(_SOMEWHERE.search(line)) for _, line in lines)}
    if not lines or any('[{"' in line for _, line in lines):  # cookies that could not be read have dividers of their own
        return result
    best = (0.0, 0, "", 0)
    for rank, divider in enumerate(DIVIDERS):
        width, times = Counter(len(_cells(line, divider)) for _, line in lines).most_common(1)[0]
        if width > 1 and (times / len(lines), -rank) > (best[0], -best[3] if best[2] else -99):
            best = (times / len(lines), width, divider, rank)
    share, width, divider, _ = best
    if not divider:
        width, divider, share = 1, ";", 1.0
    if share < 0.5:
        return result
    good = [_cells(line, divider) for _, line in lines if len(_cells(line, divider)) == width]
    result["wrong"] = [number for number, line in lines if len(_cells(line, divider)) != width]
    columns: List[str] = []
    for place in range(width):
        cells = [row[place] for row in good]
        if "email" not in columns and _share(cells, _EMAIL) > 0.5:
            columns.append("email")
        elif "secret_key" not in columns and place and _share(cells, _KEY) > 0.5:
            columns.append("secret_key")
        elif "twofa_url" not in columns and _share(cells, _LINK) > 0.5:
            columns.append("twofa_url")
        elif place == 0:
            columns.append("name")
        elif "password" not in columns:
            columns.append("password")
        else:
            number = sum(name.startswith("extra") for name in columns) + 1
            columns.append("extra" if number == 1 else f"extra{number}")
    result["columns"] = columns
    result["template"] = divider.join("{" + name + "}" for name in columns)
    return result
