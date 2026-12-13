"""Proxy partner links shown on the Proxies page. The bundled list is empty until the owner fills it."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from urllib.parse import urlsplit

LOGGER = logging.getLogger(__name__)
MAX_PARTNERS = 4


def _default_file() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")).resolve() / "partners" / "proxy.json"
    return Path(__file__).resolve().parents[2] / "partners" / "proxy.json"


DEFAULT_FILE = _default_file()


def _valid_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        parsed.port
    except ValueError:
        return False
    return (parsed.scheme == "https" and bool(parsed.hostname) and "." in parsed.hostname
            and not parsed.username and not parsed.password
            and not any(character.isspace() or ord(character) < 32 for character in value))


def load_proxy_partners(path: Path | None = None) -> list[dict[str, str]]:
    """Return validated partner entries; a missing or malformed file yields an empty list."""
    try:
        data = json.loads(Path(path or DEFAULT_FILE).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        LOGGER.warning("Proxy partner list is unreadable; no partner links are shown")
        return []
    rows = data.get("partners") if isinstance(data, dict) else None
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
