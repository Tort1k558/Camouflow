"""New address of a mobile proxy by the link that its provider gives.

The links are kept on this computer, also for proxies of a team: a link is as good as a password.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Callable, Dict, Tuple
from urllib.parse import urlsplit

from app.services import internet
from app.core.proxy_utils import parse_proxy
from app.services.proxy_health import probe_proxy_endpoint
from app.storage import db
from app.storage.db import db_get_setting, db_set_setting

SETTING = "proxy_ip_links"
ANSWER_SECONDS = 90  # some providers answer only when the modem is back
WAIT_SECONDS = 90
STEP_SECONDS = 4


def key(proxy: str) -> str:
    """The same for all ways to write one proxy: with a scheme or without, user in front or behind."""
    try:
        _, details = parse_proxy(str(proxy or "").strip())
    except Exception:
        return ""
    if details is None:
        return ""
    text = json.dumps([details.host, str(details.port), details.username or "", details.password or ""])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_link(link: str) -> bool:
    try:
        parts = urlsplit(link)
        return parts.scheme in ("http", "https") and bool(parts.hostname) and not re.search(r"\s", link) and len(link) <= 2000
    except ValueError:
        return False


_read: Tuple[str, Dict[str, str]] = ("{}", {})


def _links() -> Dict[str, str]:
    """Not to be changed; the text is taken apart again only when it has changed."""
    global _read
    text = db_get_setting(SETTING) or "{}"
    if text != _read[0]:
        try:
            links = json.loads(text)
        except ValueError:
            links = {}
        _read = (text, links if isinstance(links, dict) else {})
    return _read[1]


def link_for(proxy: str) -> str:
    return str(_links().get(key(proxy)) or "")


def save_link(proxy: str, link: str, before: str = "") -> None:
    """An empty link removes it. `before` is the proxy as it was when it is being edited."""
    link = link.strip()
    if link and not is_link(link):
        raise ValueError("The link to change IP must start with http:// or https://")
    with db._STORAGE_LOCK:
        links = dict(_links())
        if before:
            links.pop(key(before), None)
        name = key(proxy)
        if name:
            links.pop(name, None)
            if link:
                links[name] = link
        db_set_setting(SETTING, json.dumps(links))


def save_links(found: Dict[str, str]) -> None:
    """Many at once: each one alone would write the settings again."""
    named = {key(proxy): link for proxy, link in found.items() if is_link(link)}
    named.pop("", None)
    if named:
        with db._STORAGE_LOCK:
            db_set_setting(SETTING, json.dumps({**_links(), **named}))


def split_line(line: str) -> Tuple[str, str]:
    """host:port:user:password[https://provider/change] or the same with a space before the link."""
    found = re.fullmatch(r"(\S+?)\s*\[(https?://[^\]\s]+)\]", line.strip()) or re.fullmatch(r"(\S+)\s+(https?://\S+)", line.strip())
    return (found[1], found[2]) if found else (line.strip(), "")


def change(proxy: str, canceled: Callable[[], bool] = lambda: False, pause: Callable[[float], None] = time.sleep) -> Dict[str, Any]:
    """Open the link and wait until the proxy really comes out somewhere else. Raises RuntimeError with a reason."""
    import httpx

    link = link_for(proxy)
    if not link:
        raise RuntimeError("This proxy has no link to change IP. Add it in the proxy settings")
    before = probe_proxy_endpoint(proxy, timeout_s=8.0)[3].get("ip")
    try:
        answer = httpx.get(link, timeout=httpx.Timeout(20, read=ANSWER_SECONDS), follow_redirects=True, **internet.settings_for(link))
    except httpx.HTTPError as error:
        raise RuntimeError(f"The provider's link did not open: {type(error).__name__}") from None  # the text may contain the link
    if answer.is_error:
        raise RuntimeError(f"The provider refused to change the IP: {answer.status_code}")
    end, last = time.monotonic() + WAIT_SECONDS, {}
    while not canceled():
        ok, _, _, meta = probe_proxy_endpoint(proxy, timeout_s=8.0)
        if ok and meta.get("ip"):
            last = dict(meta)
            if meta["ip"] != before:
                return last
        if time.monotonic() >= end:
            break
        pause(STEP_SECONDS)
    if last:
        raise RuntimeError(f"The provider answered, but the IP is still {last['ip']}. Try again later")
    raise RuntimeError("The provider answered, but the proxy has not come back yet. Check it in a minute")
