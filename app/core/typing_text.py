"""Typing as a person does: key by key, adding to what is already in the field.

The driver knows only the keys of an English keyboard and inserts other letters without a key press.
A page can see that a letter appeared and no key was pressed. In Chromium browsers Russian letters
are sent here as presses of the Russian layout; Firefox offers no way to do it.
"""

from __future__ import annotations

import asyncio
import random
import re
import weakref
from typing import Any, Optional, Tuple

from .page_actions import click, fill, hold, native

_KEYS = {**{letter: (code, ord(code[-1])) for letter, code in zip("йцукенгшщзфывапролдячсмить", [f"Key{key}" for key in "QWERTYUIOPASDFGHJKLZXCVBNM"])},
         "х": ("BracketLeft", 219), "ъ": ("BracketRight", 221), "ж": ("Semicolon", 186), "э": ("Quote", 222), "б": ("Comma", 188), "ю": ("Period", 190), "ё": ("Backquote", 192)}
_SHIFT = 8
_SHIFT_FIRST, _SHIFT_LAST = (0.04, 0.12), (0.01, 0.05)  # Shift goes down before the letter and up after it
_WITH_SHIFT = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ~!@#$%^&*()_+{}|:"<>?')
# Fields where a half-typed value has no meaning.
_WHOLE = {"date", "time", "month", "week", "datetime-local", "color", "range"}
_DATE = re.compile(r"(\d{4})-(\d\d)-(\d\d)")
STATE = """element => {
    const editable = element.matches('input,textarea');
    const rich = !editable && element.isContentEditable;
    return {editable, rich, type: editable ? element.type || '' : '', value: editable ? element.value : rich ? element.innerText.replace(/\\n$/, '') : '', focused: element.getRootNode().activeElement === element,
            counted: editable && element.selectionStart !== null,
            end: editable && element.selectionStart !== null ? element.selectionStart === element.value.length && element.selectionEnd === element.value.length : true};
}"""
_sessions: "weakref.WeakKeyDictionary[Any, Any]" = weakref.WeakKeyDictionary()


async def _session(page: Any) -> Optional[Any]:
    """A protocol session of a Chromium page, or None for Firefox."""
    if page not in _sessions:
        try:
            _sessions[page] = await page.context.new_cdp_session(page)
        except Exception:
            _sessions[page] = None
    return _sessions[page]


async def _press_letter(session: Any, letter: str) -> None:
    code, number = _KEYS[letter.lower()]
    upper = letter != letter.lower()
    event = {"key": letter, "code": code, "windowsVirtualKeyCode": number, "nativeVirtualKeyCode": number, "modifiers": _SHIFT if upper else 0}
    shift = {"key": "Shift", "code": "ShiftLeft", "windowsVirtualKeyCode": 16, "nativeVirtualKeyCode": 16}
    if upper:
        await session.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **shift, "modifiers": _SHIFT})
        await asyncio.sleep(random.uniform(*_SHIFT_FIRST))
    await session.send("Input.dispatchKeyEvent", {"type": "keyDown", **event, "text": letter, "unmodifiedText": letter})
    await asyncio.sleep(hold() / 1000)
    await session.send("Input.dispatchKeyEvent", {"type": "keyUp", **event})
    if upper:
        await asyncio.sleep(random.uniform(*_SHIFT_LAST))
        await session.send("Input.dispatchKeyEvent", {"type": "keyUp", **shift, "modifiers": 0})


async def press_keys(page: Any, text: str, pace: Tuple[float, float], new_line: str = "Enter") -> None:
    """Type into the focused field."""
    keyboard = native(page).keyboard  # under the one of CloakBrowser
    down, up = keyboard.down, keyboard.up

    async def plain(letter: str) -> None:
        if letter == "\n":
            await keyboard.press(new_line, delay=hold())
        elif " " <= letter <= "~":
            await keyboard.press(letter, delay=hold())
        else:
            await keyboard.type(letter)

    session = await _session(page) if any(letter.lower() in _KEYS for letter in text) else None
    for letter in text:
        if session is not None and letter.lower() in _KEYS:
            await _press_letter(session, letter)
        elif letter in _WITH_SHIFT:
            await down("Shift")
            try:
                await asyncio.sleep(random.uniform(*_SHIFT_FIRST))
                await plain(letter)
                await asyncio.sleep(random.uniform(*_SHIFT_LAST))
            finally:
                await up("Shift")
        else:
            await plain(letter)
        await asyncio.sleep(max(0.012, random.uniform(*pace) - 0.05))  # the hold is a part of the pace


async def _type_date(locator: Any, now: str, value: str, press: Any) -> bool:
    """Day, month and year one after another, in the order in which this browser shows them."""
    parts = dict(zip(("year", "month", "day"), _DATE.fullmatch(value).groups()))
    found = _DATE.fullmatch(now)
    there = dict(zip(("year", "month", "day"), found.groups())) if found else {}
    order = await locator.evaluate("""() => new Intl.DateTimeFormat(navigator.language).formatToParts(new Date())
        .map(part => part.type).filter(type => ['year', 'month', 'day'].includes(type))""")
    if sorted(order) != ["day", "month", "year"]:
        return False
    for _ in order:  # the click may have met any of them
        await press("ArrowLeft")
    for number, part in enumerate(order):
        if there.get(part) == parts[part]:  # many pages load again at every change
            await press("ArrowRight")
            continue
        for digit in parts[part]:
            await press(digit)
            await asyncio.sleep(random.uniform(0.03, 0.12))
        if part == "year" and number < 2:  # it may have six digits, so the browser waits
            await press("ArrowRight")
    return (await locator.evaluate(STATE))["value"] == value


async def type_text(locator: Any, value: str, pace: Tuple[float, float] = (0.05, 0.25), paste_over: int = 0, **options: Any) -> None:
    """Make the field contain `value`. A long addition is inserted at once when `paste_over` is set."""
    page = locator.page
    keyboard = native(page).keyboard

    async def press(key: str) -> None:
        await keyboard.press(key, delay=hold())

    state = await locator.evaluate(STATE, timeout=options.get("timeout", 30_000))
    rich = bool(state.get("rich"))
    dated = state["type"] == "date" and _DATE.fullmatch(value) is not None
    if not (state["editable"] or rich) or state["type"] in _WHOLE and not dated:
        await fill(locator, value, **options)
        return
    now = state["value"]
    if now == value:
        return
    if not state["focused"]:
        await click(locator, **options)
        state = await locator.evaluate(STATE)
    if not state["focused"]:
        await fill(locator, value, **options)
        return
    if dated:
        try:
            done = await _type_date(locator, now, value, press)
        except Exception:  # the page was loaded again in the middle
            done = False
        if not done:
            await fill(locator, value, **options)
        return
    if now and not state["end"] and "\n" not in now:
        await press("End")
    simple = state.get("counted", True) and not rich  # a number field and an editor do not tell where the cursor is
    if value.startswith(now) and "\n" not in now and (simple or not now):
        rest = value[len(now):]
    elif simple and now.startswith(value) and len(now) - len(value) <= 20 and value and "\n" not in now:
        for _ in range(len(now) - len(value)):
            await press("Backspace")
            await asyncio.sleep(random.uniform(0.03, 0.09))
        rest = ""
    else:
        await press("ControlOrMeta+A")
        await press("Backspace")
        rest = value
    if paste_over and len(rest) > paste_over:
        await (keyboard.insert_text if hasattr(keyboard, "insert_text") else keyboard.insertText)(rest)
    else:
        # Enter alone sends the message in many editors.
        await press_keys(page, rest, pace, **({"new_line": "Shift+Enter"} if rich else {}))
    # A field that formats what is typed can end up different; then the whole value is set as before.
    result = (await locator.evaluate(STATE))["value"]
    if (result != value if not rich else result.split() != value.split()):
        await fill(locator, value, **options)
