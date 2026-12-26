"""Typing as a person does: key by key, adding to what is already in the field.

The driver knows only the keys of an English keyboard and inserts other letters without a key press.
A page can see that a letter appeared and no key was pressed. In Chromium browsers Russian letters
are sent here as presses of the Russian layout; Firefox offers no way to do it.
"""

from __future__ import annotations

import asyncio
import random
import weakref
from typing import Any, Optional, Tuple

from .page_actions import click, fill, hold, native

_KEYS = {**{letter: (code, ord(code[-1])) for letter, code in zip("йцукенгшщзфывапролдячсмить", [f"Key{key}" for key in "QWERTYUIOPASDFGHJKLZXCVBNM"])},
         "х": ("BracketLeft", 219), "ъ": ("BracketRight", 221), "ж": ("Semicolon", 186), "э": ("Quote", 222), "б": ("Comma", 188), "ю": ("Period", 190), "ё": ("Backquote", 192)}
_SHIFT = 8
_SHIFT_FIRST, _SHIFT_LAST = (0.04, 0.12), (0.01, 0.05)  # Shift goes down before the letter and up after it
_WITH_SHIFT = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ~!@#$%^&*()_+{}|:"<>?')
# Fields where a half-typed value has no meaning.
_WHOLE = {"date", "time", "month", "week", "datetime-local", "color", "range", "number"}
STATE = """element => {
    const editable = element.matches('input,textarea');
    return {editable, type: element.type || '', value: editable ? element.value : '', focused: element.getRootNode().activeElement === element,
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


async def press_keys(page: Any, text: str, pace: Tuple[float, float]) -> None:
    """Type into the focused field."""
    keyboard = native(page).keyboard  # under the one of CloakBrowser
    down, up = keyboard.down, keyboard.up

    async def plain(letter: str) -> None:
        if letter == "\n":
            await keyboard.press("Enter", delay=hold())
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


async def type_text(locator: Any, value: str, pace: Tuple[float, float] = (0.05, 0.25), paste_over: int = 0, **options: Any) -> None:
    """Make the field contain `value`. A long addition is inserted at once when `paste_over` is set."""
    page = locator.page
    keyboard = native(page).keyboard

    async def press(key: str) -> None:
        await keyboard.press(key, delay=hold())

    state = await locator.evaluate(STATE, timeout=options.get("timeout", 30_000))
    if not state["editable"] or state["type"] in _WHOLE:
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
    if now and not state["end"] and "\n" not in now:
        await press("End")
    if value.startswith(now) and "\n" not in now:
        rest = value[len(now):]
    elif now.startswith(value) and len(now) - len(value) <= 20 and value and "\n" not in now:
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
        await press_keys(page, rest, pace)
    # A field that formats what is typed can end up different; then the whole value is set as before.
    if (await locator.evaluate(STATE))["value"] != value:
        await fill(locator, value, **options)
