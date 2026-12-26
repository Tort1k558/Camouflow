"""Pages that a profile opens by itself when a person starts it."""

from __future__ import annotations

from typing import Any, Iterable, List
from urllib.parse import urlsplit

KEY = "start_pages"  # in the settings of a profile, and for all profiles in the settings of the program
LIMIT = 20


def _site(url: str) -> str:
    host = urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def parse(text: str) -> List[str]:
    """One address in a line, with or without https://. "Name::address" of Dolphin is understood, too."""
    pages: List[str] = []
    for number, line in enumerate(str(text or "").splitlines(), start=1):
        line = line.strip().rpartition("::")[2].strip() if "::" in line and "[" not in line else line.strip()
        if not line:
            continue
        url = line if "://" in line else f"https://{line}"
        try:
            parts = urlsplit(url)
            good = parts.scheme in ("http", "https") and bool(parts.hostname) and ("." in parts.hostname or ":" in parts.hostname or parts.hostname == "localhost") and parts.port != 0
        except ValueError:
            good = False
        if not good or any(letter.isspace() for letter in url) or len(url) > 2000:
            raise ValueError(f"Start page in line {number} is not an address")
        if url not in pages:
            pages.append(url)
    if len(pages) > LIMIT:
        raise ValueError(f"Up to {LIMIT} start pages")
    return pages


def stored(value: Any) -> List[str]:
    """What the settings hold; anything that is not an address is left out."""
    pages = []
    for item in value if isinstance(value, list) else []:
        try:
            pages += parse(item) if isinstance(item, str) else []
        except ValueError:
            continue
    return pages[:LIMIT]


def missing(pages: Iterable[str], tabs: Iterable[str]) -> List[str]:
    """Start pages whose site is not among the tabs that come back anyway."""
    here = {_site(url) for url in tabs}
    return [url for url in pages if _site(url) not in here]
