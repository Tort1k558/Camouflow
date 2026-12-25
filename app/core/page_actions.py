"""Page actions whose result is checked."""

from __future__ import annotations

import asyncio
import random
from typing import Any

ATTEMPTS = 3
FOCUSED = "element => { const active = element.getRootNode().activeElement; return active === element || element.contains(active); }"
# Where the button went down, compared with the place of the element at that moment. The answer lives in a
# handle of the program; nothing is added to the page.
AIM = """element => {
    const state = {missed: false}, view = element.ownerDocument.defaultView;
    const down = event => {
        view.removeEventListener('mousedown', down, true);
        const box = element.getBoundingClientRect();
        const inside = event.clientX >= box.left - 1 && event.clientX <= box.right + 1 && event.clientY >= box.top - 1 && event.clientY <= box.bottom + 1;
        state.missed = !inside && !event.composedPath().includes(element);
        state.done = true;
    };
    view.addEventListener('mousedown', down, true);
    state.forget = () => view.removeEventListener('mousedown', down, true);
    return state;
}"""


def _humanized(locator: Any) -> bool:
    """CloakBrowser replaces the mouse of its pages; other browsers let the driver check the target."""
    return hasattr(getattr(locator, "page", None), "_original")


async def click(locator: Any, **options: Any) -> None:
    """Click and make sure that the click went to the element.

    Only a click seen outside the element is repeated: a second press of a button that did get the
    first one could buy or send something twice.
    """
    if not _humanized(locator):
        await locator.click(**options)
        return
    for _ in range(ATTEMPTS):
        try:
            aim = await locator.evaluate_handle(AIM, timeout=options.get("timeout", 30_000))
        except Exception:
            aim = None  # the click itself explains what is wrong
        await locator.click(**options)
        if aim is None:
            return
        try:
            missed = await asyncio.wait_for(aim.evaluate("state => { state.forget(); return state.missed; }"), 3)
        except Exception:
            return  # the click has opened another page
        if not missed:
            return
        await asyncio.sleep(0.2)
    raise RuntimeError("The element moved away from the mouse")


async def fill(locator: Any, value: str, **options: Any) -> None:
    """Replace the text of a field and make sure that something has arrived.

    The humanized keyboard first clicks the field; after a miss the text goes nowhere. A field may
    change what is typed, a phone number for example, so only an empty one counts as a failure.
    """
    for _ in range(ATTEMPTS):
        await locator.fill(value, **options)
        if not value or not _humanized(locator):
            return
        try:
            if await locator.input_value(timeout=3000):
                return
        except Exception:
            return  # not an ordinary field, or the page has moved on
    raise RuntimeError("The text did not arrive in the field")


async def press(locator: Any, key: str, **options: Any) -> None:
    """Press a key in an element and make sure that the element has it.

    CloakBrowser clicks the element first. After a miss, Enter would go to the page and nothing would happen.
    """
    if not _humanized(locator):
        await locator.press(key, **options)
        return
    timeout = options.get("timeout", 30_000)
    if not await locator.evaluate(FOCUSED, timeout=timeout):
        await locator.focus(timeout=timeout)
        await asyncio.sleep(random.uniform(0.05, 0.15))
    await locator.page._original.keyboard_press(key)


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
