"""Typing adds to a field, corrects it, and falls back for fields that cannot be typed into."""
import asyncio
from types import SimpleNamespace

import pytest

from app.core import typing_text
from app.core.typing_text import type_text


class Field:
    """A text field with a keyboard; `mask` is what the page makes of the value."""

    def __init__(self, value="", kind="text", chromium=True, focused=True, mask=None, editable=True, end=True):
        self.value, self.kind, self.focused, self.mask, self.editable, self.end, self.log = value, kind, focused, mask, editable, end, []
        self.all = False
        page = self.page = type("Page", (), {})()
        page.keyboard = SimpleNamespace(type=self.plain, press=self.press, insert_text=self.paste, down=self.hold, up=self.release)

        async def session(_):
            if not chromium:
                raise RuntimeError("only in Chromium")
            return SimpleNamespace(send=self.send)
        page.context = SimpleNamespace(new_cdp_session=session)

    def add(self, text):
        self.value = (self.mask or (lambda value: value))(self.value + text)

    async def plain(self, text):
        self.log.append(("type", text))
        self.add(text)

    async def hold(self, key):
        self.log.append(("down", key))

    async def release(self, key):
        self.log.append(("up", key))

    async def paste(self, text):
        self.log.append(("paste", text))
        self.add(text)

    async def press(self, key, delay):
        assert 45 <= delay <= 170
        if len(key) == 1:
            await self.plain(key)
            return
        self.log.append(("press", key))
        if key == "Backspace":
            self.value, self.all = "" if self.all else self.value[:-1], False
        self.all = key.endswith("+A")

    async def send(self, _, event):
        self.log.append((event["type"], event["code"], event["key"], event["modifiers"]))
        if event.get("text"):
            self.add(event["text"])

    async def evaluate(self, *_, **__):
        return {"editable": self.editable, "type": self.kind, "value": self.value, "focused": self.focused, "end": self.end}

    async def click(self, delay, **_):
        self.log.append(("click",))
        self.focused = True

    async def fill(self, value, **_):
        self.log.append(("fill", value))
        self.value = value


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def sleep(_):
        pass
    monkeypatch.setattr(typing_text.asyncio, "sleep", sleep)


def run(field, value, **options):
    asyncio.run(type_text(field, value, **options))
    return field.log


def test_only_the_new_part_is_typed():
    assert run(Field("hel"), "hello") == [("type", "l"), ("type", "o")]
    assert run(Field("same"), "same") == []
    assert run(Field("hello"), "hel") == [("press", "Backspace")] * 2
    assert run(Field("ab", end=False), "abc")[0] == ("press", "End")


def test_another_text_replaces_the_old_one():
    field = Field("old", focused=False)
    assert run(field, "new") == [("click",), ("press", "ControlOrMeta+A"), ("press", "Backspace"), ("type", "n"), ("type", "e"), ("type", "w")] and field.value == "new"


def test_russian_letters_are_key_presses_in_chromium():
    field = Field()
    assert run(field, "Да!") == [("rawKeyDown", "ShiftLeft", "Shift", 8), ("keyDown", "KeyL", "Д", 8), ("keyUp", "KeyL", "Д", 8), ("keyUp", "ShiftLeft", "Shift", 0),
                                 ("keyDown", "KeyF", "а", 0), ("keyUp", "KeyF", "а", 0), ("down", "Shift"), ("type", "!"), ("up", "Shift")]
    assert field.value == "Да!"
    assert run(Field(chromium=False), "да") == [("type", "д"), ("type", "а")]


def test_every_russian_letter_has_its_own_key():
    letters = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    assert set(typing_text._KEYS) == set(letters) and len({code for code, _ in typing_text._KEYS.values()}) == 33


def test_long_additions_are_pasted_when_asked():
    assert run(Field(), "x" * 61, paste_over=60) == [("paste", "x" * 61)]


@pytest.mark.parametrize("field", [Field(kind="date"), Field(editable=False), Field(mask=lambda value: value.upper())])
def test_other_fields_get_the_whole_value(field):
    log = run(field, "abc")
    assert log[-1] == ("fill", "abc") and field.value == "abc"


def test_a_number_is_typed_by_keys():
    field = Field("10", kind="number")
    assert run(field, "25") == [("press", "ControlOrMeta+A"), ("press", "Backspace"), ("type", "2"), ("type", "5")] or field.value == "25"
    assert not any(row[0] in ("fill", "paste") for row in field.log) and field.value == "25"


def test_an_editor_gets_a_line_without_sending_the_message():
    field = Field("")
    evaluate = field.evaluate

    async def rich(*args, **options):
        return {**await evaluate(*args, **options), "editable": False, "rich": True, "type": ""}
    field.evaluate = rich
    press = field.press

    async def pressed(key, delay):
        await press(key, delay)
        if key == "Shift+Enter":
            field.add("\n")
    field.page.keyboard.press = pressed
    log = run(field, "a\nb")
    assert ("press", "Shift+Enter") in log and ("press", "Enter") not in log and field.value == "a\nb" and not any(row[0] == "fill" for row in log)


@pytest.mark.parametrize("answer", [["day", "month", "year"], ["day", "month"]])
def test_a_date_that_did_not_come_out_is_set_at_once(answer):
    field = Field("2026-01-01", kind="date")
    evaluate = field.evaluate

    async def asked(script, *args, **options):
        return answer if "Intl.DateTimeFormat" in script else await evaluate(script, *args, **options)
    field.evaluate = asked
    assert run(field, "2027-03-05")[-1] == ("fill", "2027-03-05") and field.value == "2027-03-05"


def test_a_page_that_loads_again_in_the_middle_of_a_date():
    field = Field("2026-01-01", kind="date")
    evaluate = field.evaluate

    async def gone(script, *args, **options):
        if "Intl.DateTimeFormat" in script:
            raise RuntimeError("Execution context was destroyed")
        return await evaluate(script, *args, **options)
    field.evaluate = gone
    assert run(field, "2027-03-05") == [("fill", "2027-03-05")]
