"""Page actions whose result is checked."""

from __future__ import annotations

import asyncio
from typing import Any

ATTEMPTS = 3


async def set_checked(locator: Any, checked: bool, **options: Any) -> None:
    """Set a checkbox and make sure that it is set.

    The humanized mouse of CloakBrowser remembers where an element was and clicks there. When the page
    moves meanwhile it misses a small checkbox and still reports success.
    """
    for _ in range(ATTEMPTS):
        await locator.set_checked(checked, **options)
        if await locator.is_checked() == checked:
            return
        await asyncio.sleep(0.2)
        if await locator.is_checked() == checked:  # some pages change it a moment later
            return
    raise RuntimeError("The checkbox did not change")
