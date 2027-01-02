"""The mouse travels to the element, buttons are held, and the driver's own methods are used."""
import asyncio
import math
from types import SimpleNamespace

import pytest

from app.core import page_actions


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def sleep(_):
        pass
    monkeypatch.setattr(page_actions.asyncio, "sleep", sleep)


class Raw:
    """The driver's object. Its public wrapper has methods that must not be called."""

    def __init__(self, box=(300, 200, 160, 40), one_box=True, checked=False, misses=0, covered=False):
        self.box, self.one_box, self.checked, self.misses, self.covered, self.log, self.moves = box, one_box, checked, misses, covered, [], []

    ratio, border = 1, (0, 0)

    async def scroll_into_view_if_needed(self, **_):
        self.log.append("scroll")

    async def bounding_box(self, **_):
        return dict(zip(("x", "y", "width", "height"), self.box)) if self.box else None

    async def evaluate(self, _):
        return [self.one_box, self.ratio, *self.border]

    async def click(self, **options):
        if self.covered:
            raise RuntimeError("covered")
        self.log.append(("click", options))
        if self.misses:
            self.misses -= 1
        else:
            self.checked = not self.checked

    async def is_checked(self, **_):
        return self.checked

    async def set_checked(self, value, **_):
        self.log.append("set_checked")
        self.checked = value

    async def fill(self, value, **options):
        self.log.append(("fill", value, options))

    async def press(self, key, **options):
        self.log.append(("press", key, options))

    async def select_option(self, value, **options):
        self.log.append(("select", value, options))


class Thing:
    pass


def element(raw, itself=False):
    async def move(x, y):
        raw.moves.append((x, y))
    page, context, locator = Thing(), Thing(), Thing()
    page._impl_obj, context._impl_obj = Thing(), Thing()
    page._impl_obj.mouse, page.context = SimpleNamespace(move=move), context
    locator._impl_obj, locator.page = raw, page
    if itself:
        page_actions.moves_by_itself(context)
    return locator


def test_the_mouse_arrives_where_the_button_is_pressed():
    raw = Raw()
    asyncio.run(page_actions.click(element(raw), timeout=5, button="right"))
    (scroll, (name, options)) = raw.log
    x, y = options["position"]["x"], options["position"]["y"]
    assert (scroll, name, options["timeout"], options["button"]) == ("scroll", "click", 5, "right") and 45 <= options["delay"] <= 170
    assert abs(x - 80) <= 14 and abs(y - 20) <= 6 and raw.moves[-1] == pytest.approx((300 + x, 200 + y)) and len(raw.moves) >= 6


@pytest.mark.parametrize("raw, moved", [(Raw(one_box=False), True), (Raw(box=(5, 5, 8, 8)), True), (Raw(box=None), False)])
def test_small_and_wrapped_elements_are_clicked_in_the_middle(raw, moved):
    asyncio.run(page_actions.click(element(raw)))
    assert "position" not in raw.log[-1][1] and bool(raw.moves) is moved


def test_a_browser_that_moves_the_mouse_itself_is_left_to_it():
    raw = Raw()
    asyncio.run(page_actions.click(element(raw, itself=True)))
    assert raw.moves == [] and raw.log[-1][1]["position"]


def test_the_choice_of_the_scenario_is_kept():
    raw = Raw()
    asyncio.run(page_actions.click(element(raw), delay=700, position={"x": 1, "y": 2}))
    assert raw.log == [("click", {"delay": 700, "position": {"x": 1, "y": 2}})]


@pytest.mark.parametrize("start, end", [((0, 0), (900, 500)), ((400, 300), (395, 310)), ((700, 90), (20, 640))])
def test_the_way(start, end):
    points = page_actions.way(start, end)
    distance = math.dist(start, end)
    assert points[-1][:2] == pytest.approx(end) and 0.05 < sum(p[2] for p in points) < 1.3
    assert all(min(math.dist(p[:2], start), math.dist(p[:2], end)) <= distance * 1.05 + 2 for p in points)
    assert page_actions.way(end, end) == []


@pytest.mark.parametrize("wanted, before, misses, clicks", [(True, False, 0, 1), (True, False, 1, 2), (False, True, 0, 1), (True, True, 0, 0)])
def test_a_missed_checkbox_is_tried_again(wanted, before, misses, clicks):
    raw = Raw(checked=before, misses=misses)
    asyncio.run(page_actions.set_checked(element(raw), wanted, timeout=5))
    assert raw.checked is wanted and sum(entry[0] == "click" for entry in raw.log if entry != "scroll") == clicks


def test_a_checkbox_that_cannot_be_changed_is_an_error_and_a_covered_one_is_set():
    with pytest.raises(RuntimeError, match="did not change"):
        asyncio.run(page_actions.set_checked(element(Raw(misses=9)), True))
    raw = Raw(covered=True)
    asyncio.run(page_actions.set_checked(element(raw), True))
    assert raw.checked and "set_checked" in raw.log


def test_the_methods_of_cloakbrowser_are_never_used():
    """They find an element by its selector on the main page and forget the frame."""
    raw = Raw()
    locator = element(raw)
    asyncio.run(page_actions.fill(locator, "text", timeout=5))
    asyncio.run(page_actions.press(locator, "Enter", timeout=5))
    asyncio.run(page_actions.select_option(locator, "two", timeout=5))
    assert raw.log[0] == ("fill", "text", {"timeout": 5}) and raw.log[1][:2] == ("press", "Enter") and raw.log[1][2]["delay"] >= 45 and raw.log[2] == ("select", "two", {"timeout": 5})


def test_no_other_module_calls_the_replaced_methods():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "app"
    found = [f"{path.name}: {match[0]}" for folder in ("core", "services") for path in (root / folder).rglob("*.py") if path.name != "page_actions.py"
             for match in re.finditer(r"\b(?:element|locator|field)\.(?:click|fill|type|press|check|uncheck|set_checked|select_option|hover|dblclick)\(", path.read_text(encoding="utf-8-sig"))]
    assert found == ['browser_interface.py: element.fill(', 'browser_interface.py: element.type(']  # the part for objects without a page


@pytest.mark.parametrize("ratio", [1, 1.25, 1.5, 2])
def test_the_mouse_stands_on_whole_pixels_of_the_screen(ratio):
    raw = Raw(box=(300.8, 200.4, 160, 40))
    raw.ratio, raw.border = ratio, (1, 1)
    asyncio.run(page_actions.click(element(raw)))
    place = raw.log[-1][1]["position"]
    pressed = (raw.box[0] + raw.border[0] + place["x"], raw.box[1] + raw.border[1] + place["y"])
    assert raw.moves and all(abs(side * ratio - round(side * ratio)) < 1e-6 for point in [*raw.moves, pressed] for side in point)
    assert max(abs(a - b) for a, b in zip(raw.moves[-1], pressed)) < 1e-6
