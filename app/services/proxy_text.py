"""One reading of a proxy for everything that opens browsers.

There were three. The check understood scheme://host:port:user:password and the others did not, so a proxy that
worked in the check was taken for no proxy at all, and team profiles opened with the real address.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple
from urllib.parse import unquote, urlsplit

SCHEMES = {"http", "https", "socks4", "socks5"}


def _behind_colons(text: str) -> Tuple[str, str, str, str]:
    """host:port:user:password; the password may have colons of its own, an IPv6 host stands in brackets."""
    if text.startswith("["):
        host, _, rest = text[1:].partition("]:")
    else:
        host, _, rest = text.partition(":")
    port, user, password = (rest.split(":", 2) + ["", ""])[:3]
    return host.strip(), port.strip().rstrip("/"), user.strip(), password.strip()


def proxy_fields(value: str) -> Dict[str, Any]:
    """Fields of a profile for a proxy in any usual form; empty when the text is not a proxy."""
    raw = str(value or "").strip()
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
    if not host or any(letter.isspace() for letter in host) or not 1 <= port <= 65535 or scheme.lower() not in SCHEMES:
        return {}
    return {"proxy_scheme": scheme.lower(), "proxy_host": host, "proxy_port": port, "proxy_user": user, "proxy_password": password}
