"""Visiting a list of sites so that a new profile has cookies and history of its own."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Tuple
from urllib.parse import urlsplit

NAME = "Visit sites"
MAX_SITES = 100
PACES: Dict[str, Tuple[int, int]] = {"quick": (5, 12), "normal": (15, 40), "slow": (40, 90)}


def addresses(text: str) -> List[str]:
    """One address per line; "example.com" is enough."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        address = line if "://" in line else "https://" + line
        try:
            parts = urlsplit(address)
            good = parts.scheme in ("http", "https") and parts.hostname and not parts.username and (("." in parts.hostname) or parts.port) and not any(c.isspace() for c in address)
        except ValueError:
            good = False
        if not good:
            raise ValueError(f"Line {number} is not an address of a site")
        found.append(address)
    found = list(dict.fromkeys(found))
    if not found:
        raise ValueError("Enter at least one site")
    if len(found) > MAX_SITES:
        raise ValueError(f"Up to {MAX_SITES} sites at a time")
    return found


def steps(sites: List[str], pace: str, light: bool = False) -> List[Dict[str, Any]]:
    low, high = PACES[pace]
    return [{"action": "start"}, {"action": "visit_sites", "sites": sites, "from_seconds": low, "to_seconds": high, "light": bool(light)}]


def minutes(count: int, pace: str) -> int:
    """About how long one profile needs, with a few seconds to open every page."""
    low, high = PACES[pace]
    return max(1, round(count * ((low + high) / 2 + 4) / 60))


async def without_pictures(route: Any) -> None:
    """Pictures and videos are most of the traffic, and cookies do not need them."""
    if route.request.resource_type in ("image", "media"):
        await route.abort()
    else:
        await route.fallback()


async def visit(page: Any, site: str, seconds: float, canceled, sleep) -> None:
    """Open a page and read it: scroll down in uneven portions, sometimes back a little."""
    await page.goto(site, wait_until="domcontentloaded", timeout=40_000)
    left, moved = seconds, False
    while left > 0 and not canceled():
        pause = min(left, random.uniform(0.8, 3.5 if moved else 2))
        await sleep(pause)
        left -= pause
        if left <= 0:
            break
        try:
            # Up only after down: at the top of a page there is nowhere to go.
            await page.mouse.wheel(0, random.choice([1, 1, 1, 1, -0.5] if moved else [1]) * random.uniform(180, 650))
            moved = True
        except Exception:
            pass  # the page is being replaced; reading goes on
