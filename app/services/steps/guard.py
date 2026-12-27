"""A page can keep the browser busy for ever, and then the time limits of the driver do not work either.

Such a step held its run, the run held the profile, and a repeating task never ran again. Here every step of a page gets
a limit of our own, well above the one that the person has set, and a canceled run does not wait for the page.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable, Dict, Optional

STUCK = "The page has stopped responding"
MARGIN = 90.0  # for the pictures and the text of a page that are saved after an ordinary error
AFTER_CANCEL = 10.0
PAGE = {"goto", "wait_for_load_state", "wait_element", "click", "type", "select_option", "set_checked", "press", "extract_text", "extract", "new_tab", "switch_tab", "close_tab"}
REPEATED = {"goto", "wait_element", "wait_for_load_state"}


class Stuck(Exception):
    pass


def seconds_allowed(step: Dict[str, Any], text: str = "") -> Optional[float]:
    """None for steps that take as long as they need: a pause, Python, a scenario inside, a request, or a wait that the person has set to 0."""
    action = str(step.get("action") or "").lower()
    if action not in PAGE:
        return None
    timeout = step.get("timeout_ms")
    try:
        wait = 30.0 if timeout in (None, "") else float(timeout) / 1000
    except (TypeError, ValueError):
        wait = 30.0
    if wait <= 0:
        return None
    if action in REPEATED:
        try:
            wait = wait * (1 + max(0, min(2, int(step.get("retry_count", 1))))) + 8
        except (TypeError, ValueError):
            wait = wait * 2 + 8
    return wait + MARGIN + (len(text) * 1.0 if action == "type" else 0)


async def watch(work: Awaitable[Any], limit: Optional[float], canceled: Callable[[], bool] = lambda: False, allowed_until: Callable[[], float] = lambda: 0.0) -> Any:
    """`allowed_until` is a moment of time.monotonic(): a large file may come longer than a page."""
    task = asyncio.ensure_future(work)
    began, stopped = time.monotonic(), 0.0
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=0.25)
            now = time.monotonic()
            if canceled():
                stopped = stopped or now
                if not task.done() and now - stopped > AFTER_CANCEL:
                    raise Stuck("Canceled by user")
            if not task.done() and limit is not None and now > max(began + limit, allowed_until()):
                raise Stuck(STUCK)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task}, timeout=2)
