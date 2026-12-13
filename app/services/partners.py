"""Proxy partner links shown on the Proxies page.

``PROXY_PARTNERS`` is empty by default, which hides the block. To show it, list
up to four providers you actually have an agreement with, for example::

    PROXY_PARTNERS = [
        {"name": "Example Proxies", "url": "https://example.com/?ref=YOUR_CODE", "note": "Residential and mobile"},
    ]

Rules: ``name`` up to 40 characters, ``note`` (optional) up to 80, ``url`` must be
``https://`` with a real host and no embedded credentials. An invalid entry is
skipped. The page always shows "Partner links. CamouFlow may earn a commission."
Clicking a button opens the link in the system browser; the app itself sends
nothing to the partner. Remove an entry when its agreement ends.

After editing this file run ``python tests/host_source_baseline.py``.
"""

from __future__ import annotations

import logging
from urllib.parse import urlsplit

LOGGER = logging.getLogger(__name__)
MAX_PARTNERS = 4

PROXY_PARTNERS: list[dict[str, str]] = []


def _valid_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        parsed.port
    except ValueError:
        return False
    return (parsed.scheme == "https" and bool(parsed.hostname) and "." in parsed.hostname
            and not parsed.username and not parsed.password
            and not any(character.isspace() or ord(character) < 32 for character in value))


def load_proxy_partners(rows: object = None) -> list[dict[str, str]]:
    """Return validated partner entries from ``rows`` or the bundled list."""
    rows = PROXY_PARTNERS if rows is None else rows
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = " ".join(str(row.get("name") or "").split())[:40]
        note = " ".join(str(row.get("note") or "").split())[:80]
        url = str(row.get("url") or "").strip()
        if not name or not _valid_url(url):
            LOGGER.warning("Ignored an invalid proxy partner entry")
            continue
        result.append({"name": name, "note": note, "url": url})
        if len(result) == MAX_PARTNERS:
            break
    return result
