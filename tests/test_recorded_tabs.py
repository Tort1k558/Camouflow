"""Work in other tabs becomes steps, and the steps wait for tabs that a site opens or closes in its own time."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services import question_recorder
from app.services.question_recorder import QuestionRecorder
from app.services.steps import tabs
from app.services.steps.base import StepResult


class Tab:
    def __init__(self, name):
        self.name, self.url = name, "about:blank" if name == "empty" else "https://site.test/" + name
        self.main_frame = SimpleNamespace(page=self, url=self.url)

    def on(self, *_):
        pass

    came_from = ""

    async def opener(self):
        return None

    async def evaluate(self, _):
        return self.came_from


async def recorder(*pages):
    made = QuestionRecorder()

    async def watch(_):
        return True
    made._watch_page = made._join = watch
    made.active, made.page, made._tabs = True, pages[0], list(pages[:1])
    return made


def brief(made):
    return [(step["action"], step.get("index", step.get("url", ""))) for step in made.steps[1:]]


@pytest.fixture(autouse=True)
def at_once(monkeypatch):
    monkeypatch.setattr(question_recorder, "SAME_MOMENT", 0.05)


async def click(made, page):
    await made._receive_event({"page": page, "frame": page.main_frame}, {"action": "click", "selector": "#a"})


@pytest.mark.parametrize("tab_first", [False, True])
def test_a_tab_opened_by_a_click_is_entered_when_something_is_done_in_it(tab_first):
    async def run():
        home, shop = Tab("home"), Tab("shop")
        made = await recorder(home)
        if tab_first:  # Firefox may tell about the tab before the click
            made._new_page(shop)
        await click(made, home)
        made._new_page(shop)
        made.navigated(shop.main_frame)
        await asyncio.sleep(0.15)
        assert brief(made) == [("click", "")] and not made.warnings
        made._go_to(shop)
        made._go_to(shop)
        made._go_to(home)
        assert brief(made)[1:] == [("switch_tab", 1), ("switch_tab", 0)]
        made._tab_closed(shop)
        assert made.steps[-1] | {"tag": ""} == {"action": "close_tab", "index": 1, "tab_index": 1, "tabs_before": 2, "tag": ""} and made.page is home
    asyncio.run(run())


def test_a_slow_page_is_known_by_the_page_it_came_from():
    async def run():
        home, shop = Tab("home"), Tab("shop")
        shop.came_from = "https://site.test/home"
        made = await recorder(home)
        made._new_page(shop)
        await click(made, shop)
        assert brief(made) == [("switch_tab", 1), ("click", "")]
    asyncio.run(run())


def test_a_tab_opened_by_the_person_starts_with_its_address():
    async def run():
        home, empty, own = Tab("home"), Tab("empty"), Tab("own")
        made = await recorder(home)
        made._new_page(empty)
        made._new_page(own)
        made.navigated(own.main_frame)
        made.navigated(empty.main_frame)
        await asyncio.sleep(0.15)
        assert brief(made) == [("new_tab", "https://site.test/own")] and made.page is own
        made._go_to(home)
        made._go_to(own)
        assert brief(made)[1:] == [("switch_tab", 0), ("switch_tab", 1)]
        made._tab_closed(own)
        assert (made.steps[-1]["index"], made.steps[-1]["tabs_before"]) == (1, 2)
        made._tab_closed(empty)
        assert len(made.steps) == 5
    asyncio.run(run())


class Base:
    async def _action_switch_tab(self, step):
        self.done.append(("switch", len(self.context.pages)))
        return StepResult.next()

    async def _action_close_tab(self, step):
        self.done.append(("close", len(self.context.pages)))
        return StepResult.next()


class Runner(tabs.TabSteps, Base):
    def __init__(self, count, change=0):
        self.context, self.done, self.page = SimpleNamespace(pages=list(range(count))), [], count - 1
        if change:
            asyncio.get_running_loop().call_later(0.15, lambda: setattr(self.context, "pages", list(range(count + change))))


@pytest.mark.parametrize("step, change, done", [
    ({"action": "switch_tab", "index": 1}, 1, [("switch", 2)]),
    ({"action": "switch_tab", "index": 1}, 0, [("switch", 1)]),
    ({"action": "switch_tab"}, 0, [("switch", 1)]),
    ({"action": "switch_tab", "from_var": "x"}, 0, [("switch", 1)]),
    ({"action": "close_tab", "index": 0, "tabs_before": 1}, 0, [("close", 1)]),
    ({"action": "close_tab", "index": 0}, 0, [("close", 1)]),
])
def test_steps_wait_for_the_site(monkeypatch, step, change, done):
    monkeypatch.setattr(tabs, "TAB_SECONDS", 0.5)
    monkeypatch.setattr(tabs, "LEAVING_SECONDS", 0.3)

    async def run():
        runner = Runner(1, change)
        await getattr(runner, "_action_" + step["action"])(step)
        return runner.done
    assert asyncio.run(run()) == done


def test_a_window_that_closed_itself_is_not_closed_again(monkeypatch):
    monkeypatch.setattr(tabs, "LEAVING_SECONDS", 1)

    async def run():
        runner = Runner(2, -1)
        await runner._action_close_tab({"index": 1, "tabs_before": 2})
        return runner.done, runner.page
    assert asyncio.run(run()) == ([], 0)
