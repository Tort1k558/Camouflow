"""Mouse and keyboard as a person uses them, the same in all browsers.

The driver alone jumps to an element and presses it for no time at all; a page sees both. Here the mouse
travels to the element and buttons are held down. The press itself is left to the driver, which makes sure
that the element is visible, stands still, and is not covered, also inside frames.

CloakBrowser replaces the methods of locators by its own. Those look an element up by its selector on the main
page and forget the frame it belongs to: a click meant for a button in a frame pressed another one outside.
So its methods are not used.
"""

from __future__ import annotations

import asyncio
import math
import random
import weakref
from typing import Any, Dict, List, Optional, Tuple

ATTEMPTS = 3
# The driver counts the place of a press from the inside of the border, whose width it takes without the fraction.
_ONE_BOX = """element => { const style = getComputedStyle(element);
    return [element.getClientRects().length === 1, devicePixelRatio, parseInt(style.borderLeftWidth) || 0, parseInt(style.borderTopWidth) || 0] }"""
_places: "weakref.WeakKeyDictionary[Any, Tuple[float, float]]" = weakref.WeakKeyDictionary()
_own_movement: "weakref.WeakSet[Any]" = weakref.WeakSet()


def native(item: Any) -> Any:
    """The driver's own object under a locator or a page, without the methods that CloakBrowser puts on top."""
    return getattr(item, "_impl_obj", item)


def moves_by_itself(context: Any) -> None:
    """Camoufox draws the way of the mouse inside the browser."""
    _own_movement.add(native(context))


def hold() -> float:
    """How long a key or a button stays down, in milliseconds."""
    return min(170.0, max(45.0, random.gauss(88, 22)))


def way(start: Tuple[float, float], end: Tuple[float, float]) -> List[Tuple[float, float, float]]:
    """Points of a slightly bent way with pauses in seconds: quick in the middle, slow at the end."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    distance = math.hypot(dx, dy)
    if distance < 2:
        return []
    count = max(6, min(38, int(distance / 14) + 5))
    seconds = min(0.65, 0.13 + distance / 2600) * random.uniform(0.85, 1.25)
    bend = random.uniform(-0.13, 0.13) * distance
    across = (-dy / distance * bend, dx / distance * bend)
    points = []
    for number in range(1, count + 1):
        part = number / count
        eased = part * part * (3 - 2 * part)
        side = math.sin(math.pi * eased)
        shake = 0 if number == count else random.uniform(-0.6, 0.6)
        points.append((start[0] + dx * eased + across[0] * side + shake, start[1] + dy * eased + across[1] * side + shake,
                       seconds / count * random.uniform(0.6, 1.4)))
    return points


def on_pixel(place: float, ratio: float) -> float:
    """A real mouse stands on whole pixels of the screen; a page sees 329.7 and knows that nobody holds it."""
    return round(place * ratio) / ratio


async def _aim(locator: Any, options: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Bring the mouse to the element. Returns the point inside it, or None for its middle."""
    raw, timeout = native(locator), options.get("timeout")
    await raw.scroll_into_view_if_needed(timeout=timeout)
    box = await raw.bounding_box(timeout=timeout)
    if not box or box["width"] < 1 or box["height"] < 1:
        return None
    middle, point = (box["width"] / 2, box["height"] / 2), None
    one_box, ratio, *border = await raw.evaluate(_ONE_BOX)
    if box["width"] >= 12 and box["height"] >= 12 and one_box:  # a wrapped link has its middle elsewhere
        aside = (min(box["width"] * 0.18, 14), min(box["height"] * 0.18, 6))
        middle = (middle[0] + random.uniform(-aside[0], aside[0]), middle[1] + random.uniform(-aside[1], aside[1]))
        middle = tuple(on_pixel(box[side] + inside, ratio) - box[side] for side, inside in zip("xy", middle))
        point = {"x": middle[0] - border[0], "y": middle[1] - border[1]}
    page = native(locator.page)
    end = (box["x"] + middle[0], box["y"] + middle[1])
    if native(locator.page.context) not in _own_movement:
        start = _places.get(page) or (random.uniform(80, 700), random.uniform(60, 420))
        for x, y, pause in way(start, end):
            await page.mouse.move(on_pixel(x, ratio), on_pixel(y, ratio))
            await asyncio.sleep(pause)
        await asyncio.sleep(random.uniform(0.03, 0.11))
    _places[page] = end
    return point


async def click(locator: Any, **options: Any) -> None:
    """Move to the element and click it once."""
    raw = native(locator)
    if raw is not locator and not {"position", "force"} & set(options):
        try:
            point = await _aim(locator, options)
        except Exception:
            point = None  # the click itself explains what is wrong
        if point is not None:
            options["position"] = point
    options.setdefault("delay", hold())
    await raw.click(**options)


async def fill(locator: Any, value: str, **options: Any) -> None:
    """Set the text of a field at once."""
    await native(locator).fill(value, **options)


async def press(locator: Any, key: str, **options: Any) -> None:
    """Press a key in an element."""
    options.setdefault("delay", hold())
    await native(locator).press(key, **options)


# Where the wanted option stands among those that the keys stop at. Nothing for lists that are not chosen from this way.
_OPTIONS = """(select, wanted) => {
    if (select.tagName !== 'SELECT' || select.disabled || !CSS.supports('selector(:open)')) return null;
    const all = [...select.options], option = all.find(o => o.value === wanted) || all.find(o => o.label === wanted);
    const open = o => !o.disabled && !(o.parentElement.tagName === 'OPTGROUP' && o.parentElement.disabled) && getComputedStyle(o).display !== 'none';
    if (!option || !open(option)) return null;
    const listed = all.filter(open);
    return { to: listed.indexOf(option), from: listed.indexOf(all[select.selectedIndex]), last: listed.length - 1, index: option.index,
             list: select.multiple || select.size > 1 }
}"""


async def _choose_by_hand(locator: Any, value: str) -> bool:
    """Open the list, go to the option with the arrows and press Enter. False: nothing was chosen, the driver has to do it.

    The driver sets the value itself and sends events that a page knows to be made by a script.
    """
    raw = native(locator)
    place = await raw.evaluate(_OPTIONS, value)
    if place is None:
        return False
    chosen = "(select, index) => select.selectedOptions.length === 1 && select.selectedIndex === index"
    if place["list"]:  # the options lie on the page
        await click(locator.locator("option").nth(place["index"]), timeout=2500)
        return await raw.evaluate(chosen, place["index"])
    if place["from"] == place["to"]:
        return False  # nothing to change; the driver tells the page about it as before
    await click(locator, timeout=2500)
    for _ in range(10):
        if await raw.evaluate("select => select.matches(':open')"):
            break
        await asyncio.sleep(0.05)
    else:
        return False  # the page has a list of its own here, and Enter would send the form
    keyboard = native(locator.page).keyboard
    ways = [(abs(place["to"] - place["from"]), "", "ArrowDown" if place["to"] > place["from"] else "ArrowUp")] if place["from"] >= 0 else []
    ways += [(place["to"], "Home", "ArrowDown"), (place["last"] - place["to"], "End", "ArrowUp")]
    count, first, arrow = min(ways)
    await asyncio.sleep(random.uniform(0.15, 0.35))
    if first:
        await keyboard.press(first, delay=hold())
    for _ in range(count):
        quick = count > 12  # a key that is held down
        await keyboard.press(arrow, delay=random.uniform(8, 16) if quick else hold())
        await asyncio.sleep(random.uniform(0.008, 0.02) if quick else random.uniform(0.04, 0.12))
    if not await raw.evaluate("select => select.matches(':open')"):
        return False
    await keyboard.press("Enter", delay=hold())
    await asyncio.sleep(0.05)
    try:
        return await raw.evaluate(chosen, place["index"], timeout=1000)
    except Exception:
        return True  # the choice has opened another page


async def select_option(locator: Any, value: str, **options: Any) -> None:
    """Choose from a list as a person does; where that is not possible, by the driver."""
    raw = native(locator)
    if raw is not locator and native(locator.page.context) not in _own_movement:
        try:
            if await _choose_by_hand(locator, value):
                return
        except Exception:
            pass  # the driver explains what is wrong
        try:
            if await raw.evaluate("select => CSS.supports('selector(:open)') && select.matches(':open')", timeout=1000):
                await native(locator.page).keyboard.press("Escape")
        except Exception:
            pass
    await raw.select_option(value=value, **options)


async def set_checked(locator: Any, checked: bool, **options: Any) -> None:
    """Set a checkbox and make sure that it is set."""
    raw = native(locator)
    limit = {"timeout": options["timeout"]} if "timeout" in options else {}
    for _ in range(ATTEMPTS):
        if await raw.is_checked(**limit) == checked:
            return
        try:
            await click(locator, **options)
        except Exception:
            await raw.set_checked(checked, **options)  # a covered box with a label of its own
        await asyncio.sleep(0.05)
        if await raw.is_checked(**limit) == checked:
            return
        await asyncio.sleep(0.2)
    if await raw.is_checked(**limit) != checked:  # some pages change it a moment later
        raise RuntimeError("The checkbox did not change")
