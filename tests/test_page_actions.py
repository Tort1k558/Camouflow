"""A checkbox that was missed is tried again, and a failure is never reported as success."""
import asyncio

import pytest

from app.core import page_actions


class Box:
    def __init__(self, misses, now=False):
        self.misses, self.now, self.calls = misses, now, []

    async def set_checked(self, checked, **options):
        self.calls.append((checked, options))
        if self.misses:
            self.misses -= 1
        else:
            self.now = checked

    async def is_checked(self):
        return self.now


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def sleep(_):
        pass
    monkeypatch.setattr(page_actions.asyncio, "sleep", sleep)


@pytest.mark.parametrize("misses, wanted, before", [(0, True, False), (1, True, False), (2, False, True)])
def test_a_miss_is_repeated(misses, wanted, before):
    box = Box(misses, before)
    asyncio.run(page_actions.set_checked(box, wanted, timeout=5))
    assert box.now is wanted and box.calls == [(wanted, {"timeout": 5})] * (misses + 1)


def test_a_checkbox_that_cannot_be_changed_is_an_error():
    with pytest.raises(RuntimeError, match="did not change"):
        asyncio.run(page_actions.set_checked(Box(9), True))


class Button:
    """A humanized locator; `results` says for every click whether it missed, or raises."""

    def __init__(self, *results, humanized=True):
        self.results, self.clicks, self.aims = list(results), [], 0
        self.page = type("Page", (), {"_original": 1} if humanized else {})()

    async def evaluate_handle(self, *_, **__):
        self.aims += 1
        return self

    async def click(self, **options):
        self.clicks.append(options)

    async def evaluate(self, _):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.mark.parametrize("results, clicks", [([False], 1), ([True, False], 2), ([RuntimeError("page was replaced")], 1)])
def test_only_a_missed_click_is_repeated(results, clicks):
    button = Button(*results)
    asyncio.run(page_actions.click(button, timeout=5))
    assert button.clicks == [{"timeout": 5}] * clicks


def test_a_button_that_keeps_moving_is_an_error():
    with pytest.raises(RuntimeError, match="moved away"):
        asyncio.run(page_actions.click(Button(True, True, True)))


def test_other_browsers_are_left_to_the_driver():
    button = Button(humanized=False)
    asyncio.run(page_actions.click(button, button="right"))
    assert button.clicks == [{"button": "right"}] and button.aims == 0


class Field(Button):
    def __init__(self, *arrived, humanized=True):
        super().__init__(humanized=humanized)
        self.arrived, self.filled = list(arrived), 0

    async def fill(self, value, **_):
        self.filled += 1

    async def input_value(self, **_):
        result = self.arrived.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


@pytest.mark.parametrize("arrived, times", [(["+7 (900)"], 1), (["", "text"], 2), ([RuntimeError("not a field")], 1)])
def test_text_that_went_nowhere_is_typed_again(arrived, times):
    field = Field(*arrived)
    asyncio.run(page_actions.fill(field, "text"))
    assert field.filled == times


def test_empty_text_and_failures():
    field = Field()
    asyncio.run(page_actions.fill(field, ""))
    assert field.filled == 1
    with pytest.raises(RuntimeError, match="did not arrive"):
        asyncio.run(page_actions.fill(Field("", "", ""), "text"))


@pytest.mark.parametrize("focused, expected", [(True, ["Enter"]), (False, ["focus", "Enter"])])
def test_a_key_goes_to_the_element(focused, expected):
    log = []

    class Input:
        page = type("Page", (), {})()

        async def evaluate(self, *_, **__):
            return focused

        async def focus(self, **_):
            log.append("focus")

    async def keyboard(key):
        log.append(key)
    Input.page._original = type("Original", (), {"keyboard_press": staticmethod(keyboard)})()
    asyncio.run(page_actions.press(Input(), "Enter", timeout=5))
    assert log == expected
