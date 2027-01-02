"""One reading of a proxy for everything that opens browsers.

There were three. The check understood scheme://host:port:user:password and the others did not, so a proxy that
worked in the check was taken for no proxy at all, and team profiles opened with the real address.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple
from urllib.parse import parse_qs, quote, unquote, urlsplit

SCHEMES = {"http", "https", "socks4", "socks5"}
_HOST = re.compile(r"(?:\d{1,3}(?:\.\d{1,3}){3}|(?:[a-z0-9_-]+\.)+[a-z][a-z0-9-]+)", re.I)
_BETWEEN = re.compile(r"[\s;,|]+")
_TELEGRAM = re.compile(r"(?:https?://(?:t|telegram)\.me/|tg://(?:resolve/)?)(proxy|socks)\?(.+)", re.I)
_VPN = re.compile(r"(?:vless|vmess|trojan|ssr?|hysteria2?|hy2|tuic|wireguard|wg|awg|vpn|anytls|naive\+https)://", re.I)
_DIGITS = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
VPN = "This is a key of a VPN, not a proxy. It works only in a VPN program. A profile needs an HTTP or SOCKS5 proxy from a proxy provider"
TELEGRAM = "This proxy works only inside Telegram. A profile needs an HTTP or SOCKS5 proxy"
LINK = "This is a link to a page, not a proxy. Open it in a browser and copy the lines with an address and a port"
PORT = "There is no port here. The provider gives it together with the address, like 203.0.113.10:8000"
NUMBERS = "There is no such address or port. Check the numbers: each part of the address is at most 255, the port at most 65535"
FORM = "This is not a proxy. Write it like 203.0.113.10:8000:login:password"


def _no_such(host: str) -> bool:
    return bool(_DIGITS.fullmatch(host)) and any(int(part) > 255 for part in host.split("."))


def why_not(text: str) -> str:
    """What the first line is that could not be taken for a proxy. People paste keys of a VPN and links of Telegram."""
    for line in (one.strip() for one in str(text or "").splitlines()):
        if not line or proxy_line(line):
            continue
        telegram = _TELEGRAM.match(line)
        if _VPN.match(line):
            return VPN
        if telegram:
            return TELEGRAM
        if re.match(r"https?://[^\s/]+/\S", line, re.I):
            return LINK
        bare = re.sub(r"^\w+://", "", line)
        host, _, port = bare.partition(":")
        number = port.split(":")[0]
        if _no_such(host) or _HOST.fullmatch(host) and number.isdecimal() and not 1 <= int(number[:9]) <= 65535:
            return NUMBERS
        if _HOST.fullmatch(bare.rstrip("/")):
            return PORT
        return FORM
    return ""


def _behind_colons(text: str) -> Tuple[str, str, str, str]:
    """host:port:user:password; the password may have colons of its own, an IPv6 host stands in brackets."""
    if text.startswith("["):
        host, _, rest = text[1:].partition("]:")
    else:
        host, _, rest = text.partition(":")
    port, user, password = (rest.split(":", 2) + ["", ""])[:3]
    return host.strip(), port.strip().rstrip("/"), user.strip(), password.strip()


def _usual_order(raw: str) -> str:
    """Sellers also write login:password:host:port and divide by spaces or semicolons. The text itself when it is not that."""
    scheme, separator, rest = raw.partition("://")
    if not separator:
        scheme, rest = "", raw
    host, _, after = rest.partition(":")
    if "@" in rest or _HOST.fullmatch(host) and after.partition(":")[0].isdecimal() and ":" in after and not re.search(r"\s", rest):
        return raw  # an ordinary form already; a login may have a semicolon of its own
    parts = [part for part in _BETWEEN.split(rest) if part]
    if len(parts) > 1 and not scheme and parts[0].lower() in SCHEMES:
        scheme, parts = parts[0], parts[1:]
    text = ":".join(parts)
    pieces = text.split(":")
    if "@" not in text and len(pieces) == 4 and _HOST.fullmatch(pieces[2]) and pieces[3].isdecimal() and not _HOST.fullmatch(pieces[0]):
        text = ":".join((pieces[2], pieces[3], pieces[0], pieces[1]))
    elif len(parts) > 1 and "@" not in text and not _HOST.fullmatch(pieces[0]):
        return raw  # words, not a proxy
    return f"{scheme}://{text}" if scheme else text


def proxy_line(value: str) -> str:
    """The proxy in a form that every part of the program reads in the same way; empty when the text is not a proxy."""
    fields = proxy_fields(value)
    if not fields:
        return ""
    host, user, password = fields["proxy_host"], fields["proxy_user"], fields["proxy_password"]
    address = f"[{host}]:{fields['proxy_port']}" if ":" in host else f"{host}:{fields['proxy_port']}"
    if not user and not password:
        text = address
    elif user and password and "[" not in address and not re.search(r"[:@/?#%\s]", user + password):
        text = f"{address}:{user}:{password}"
    else:
        text = f"{quote(user, safe='')}:{quote(password, safe='')}@{address}"
    # without a scheme the check finds out whether it is HTTP or SOCKS5
    named = "://" in str(value) or _BETWEEN.split(str(value).strip())[0].lower() in SCHEMES
    return f"{fields['proxy_scheme']}://{text}" if named else text


def proxy_fields(value: str) -> Dict[str, Any]:
    """Fields of a profile for a proxy in any usual form; empty when the text is not a proxy."""
    telegram = _TELEGRAM.fullmatch(str(value or "").strip())
    if telegram and telegram[1].lower() == "socks":  # an ordinary SOCKS5 behind a link
        asked = {name: found[0] for name, found in parse_qs(telegram[2]).items()}
        login = f"{quote(asked.get('user', ''), safe='')}:{quote(asked.get('pass', ''), safe='')}@" if asked.get("user") else ""
        value = f"socks5://{login}{asked.get('server', '')}:{asked.get('port', '')}"
    raw = _usual_order(str(value or "").strip())
    scheme, separator, rest = raw.partition("://")
    if not separator:
        scheme, rest = "socks5", raw
    try:
        parsed = urlsplit(f"x://{rest}")
        host, port, user, password = parsed.hostname or "", parsed.port, unquote(parsed.username or ""), unquote(parsed.password or "")
        usual = bool(host and port)
    except ValueError:  # the port is followed by a login
        usual = False
    if not usual:
        host, port, user, password = _behind_colons(rest)
    try:
        port = int(port)
    except (TypeError, ValueError):
        return {}
    if not host or any(letter.isspace() for letter in host) or not 1 <= port <= 65535 or scheme.lower() not in SCHEMES or _no_such(host):
        return {}
    return {"proxy_scheme": scheme.lower(), "proxy_host": host, "proxy_port": port, "proxy_user": user, "proxy_password": password}
