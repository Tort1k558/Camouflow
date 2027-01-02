"""Visiting a list of sites so that a new profile has cookies and history of its own."""

from __future__ import annotations

import asyncio
import random
from typing import Any, Dict, List, Tuple
from urllib.parse import urlsplit

NAME = "Visit sites"
MAX_SITES = 100
# Opened in Glint on 30 December 2026: each answered without a question for robots and left cookies.
EXAMPLES: Dict[str, Tuple[str, ...]] = {
    "ru": ("ru.wikipedia.org", "dzen.ru", "mail.ru", "lenta.ru", "rbc.ru", "gismeteo.ru", "habr.com", "sports.ru", "championat.com", "kp.ru", "eda.ru", "drom.ru", "auto.ru", "hh.ru", "cian.ru", "litres.ru", "kinoafisha.info", "afisha.ru"),
    "en": ("en.wikipedia.org", "bbc.com", "cnn.com", "theguardian.com", "weather.com", "ebay.com", "github.com", "allrecipes.com", "ikea.com", "nytimes.com", "goodreads.com"),
}
EXAMPLES_AT_ONCE = 8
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


def examples(language: str) -> List[str]:
    """Other ones every time, so that all people do not get the same history."""
    return random.sample(EXAMPLES.get(language, EXAMPLES["en"]), EXAMPLES_AT_ONCE)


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


async def with_pictures_again(page: Any, seconds: float = 3) -> None:
    """After some sites (mail.ru) the browser never confirms it, and the run would stay "running" for ever.

    The handler itself is taken away before the browser is asked, so pictures load in any case.
    """
    asked = asyncio.ensure_future(page.unroute("**/*", without_pictures))
    asked.add_done_callback(lambda done: done.cancelled() or done.exception())  # it may fail later, when the browser closes
    await asyncio.wait({asked}, timeout=seconds)


async def open_page(page: Any, address: str, **how: Any) -> Any:
    """After a site that did not open the browser shows its page of errors a moment later, and that breaks the next opening.

    Without a second try one dead site spoils all that follow: each is broken by the one before it.
    """
    for left in (2, 1, 0):
        try:
            return await page.goto(address, **how)
        except Exception as error:
            if not left or "interrupted by another navigation" not in str(error):
                raise
            await asyncio.sleep(0.5)


async def visit(page: Any, site: str, seconds: float, canceled, sleep) -> None:
    """Open a page and read it: scroll down in uneven portions, sometimes back a little."""
    await open_page(page, site, wait_until="domcontentloaded", timeout=40_000)
    left, moved = seconds, False
    while left > 0 and not canceled():
        pause = min(left, random.uniform(0.8, 3.5 if moved else 2))
        await sleep(pause)
        left -= pause
        if left <= 0:
            break
        try:
            # Up only after down: at the top of a page there is nowhere to go.
            back = moved and random.random() < 0.2
            for _ in range(random.randint(1, 3) if back else random.randint(2, 6)):
                await page.mouse.wheel(0, -100 if back else 100)  # a wheel turns by equal clicks, never by 437.2 at once
                await asyncio.sleep(random.uniform(0.03, 0.14))
            moved = True
        except Exception:
            pass  # the page is being replaced; reading goes on
