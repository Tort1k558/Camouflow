import asyncio
import json
from types import SimpleNamespace

import pytest

from app.services.ai_agent.actions import ActionError, execute_action, validate_action
from app.services.ai_agent.loop import AgentSession, same_target


def test_a_fact_can_be_extracted_by_its_text():
    action = validate_action({"name": "extract", "text": "47.82", "variable": "price"}, 0)
    assert action == {"name": "extract", "text": "47.82", "variable": "price", "format": "text"}


@pytest.mark.parametrize("payload", [{"text": "", "variable": "price"}, {"text": "a", "variable": "price", "format": "table"}, {"text": "a", "index": 0, "variable": "price"},
                                     {"text": "a", "variable": "name"}, {"variable": "price"}])
def test_unclear_extraction_is_refused(payload):
    with pytest.raises(ActionError):
        validate_action({"name": "extract", **payload}, 1)


class Page:
    url = "https://shop.test/"

    def __init__(self, selector="p.price"):
        self.selector, self.snapshots, self.clicked = selector, [], []

    async def evaluate(self, script, argument=None):
        if argument is not None:
            return self.selector
        return self.snapshots.pop(0) if len(self.snapshots) > 1 else self.snapshots[0]

    def locator(self, selector):
        async def value(script):
            return "47.82"

        async def click(**kwargs):
            self.clicked.append(selector)
        return SimpleNamespace(evaluate=value, click=click)

    async def wait_for_load_state(self, *args, **kwargs):
        pass


def test_the_saved_step_does_not_contain_the_value():
    steps, _, value = asyncio.run(execute_action(Page(), {"name": "extract", "text": "47.82", "variable": "price", "format": "text"}, []))
    assert value == "47.82" and steps[0]["selector"] == "p.price" and steps[0]["to_var"] == "price" and "47.82" not in json.dumps(steps)
    with pytest.raises(ActionError, match="not visible"):
        asyncio.run(execute_action(Page(""), {"name": "extract", "text": "x", "variable": "price", "format": "text"}, []))


def element(index, selector, text="Next", **extra):
    return {"index": index, "tag": "a", "selector": selector, "text": text, **extra}


def test_only_the_chosen_element_matters():
    before = {"url": "u", "elements": [element(0, "#banner"), element(1, "#next")]}
    moved = {"url": "u", "elements": [element(0, "#new"), element(1, "#other"), element(2, "#next")]}
    click = {"name": "click", "index": 1}
    assert same_target(click, before, moved)
    assert not same_target(click, before, {**moved, "url": "v"})
    assert not same_target(click, before, {"url": "u", "elements": [element(0, "#next", text="Delete account")]})
    assert not same_target(click, before, {"url": "u", "elements": [element(0, "#banner")]})
    assert same_target({"name": "scroll"}, before, moved)


class Client:
    def __init__(self, actions):
        self.actions, self.messages = list(actions), []

    async def next_action(self, messages, element_count):
        self.messages.append([row["content"] for row in messages])
        return "", validate_action(self.actions.pop(0), element_count)


def run(page, actions, **options):
    client = Client(actions)
    result = asyncio.run(AgentSession(page, client, "What is the price?", dom_js="snapshot", **options).run())
    return client, result


SNAPSHOT = {"url": Page.url, "title": "", "text": "Price 47.82 " * 9, "elements": [element(0, "#next")]}
DONE = {"name": "done", "status": "success", "result": "It costs 47.82"}


def test_answer_without_saved_facts_is_questioned_once():
    page = Page()
    page.snapshots = [SNAPSHOT]
    client, result = run(page, [DONE, {"name": "extract", "text": "47.82", "variable": "price"}, DONE])
    assert result["status"] == "success" and result["outputs"] == {"price": "47.82"} and "Nothing is saved yet" in client.messages[1][-2]
    client, result = run(page, [DONE, DONE])
    assert result["status"] == "success" and result["outputs"] == {} and len(client.messages) == 2


def test_answer_on_the_last_step_is_accepted():
    page = Page()
    page.snapshots = [SNAPSHOT]
    client, result = run(page, [DONE], max_steps=1)
    assert result["status"] == "success" and len(client.messages) == 1


def test_failure_is_not_questioned():
    page = Page()
    page.snapshots = [SNAPSHOT]
    client, result = run(page, [{**DONE, "status": "failed"}])
    assert result["status"] == "failed" and len(client.messages) == 1


def test_action_is_performed_although_a_banner_appeared():
    page = Page()
    changed = {**SNAPSHOT, "elements": [element(0, "#banner", text="Sale"), element(1, "#next")]}
    page.snapshots = [SNAPSHOT, changed]

    async def approve(action, elements):
        return ""
    _, result = run(page, [{"name": "click", "index": 0}, {**DONE, "status": "failed"}], before_action=approve)
    assert page.clicked == ["#next"] and "click" in [step["action"] for step in result["steps"]]


@pytest.mark.parametrize("text,reading,replaced", [("45 comments", False, True), ("Next", False, False), ("2", False, False), ("Breaking headline", True, True), ("Глава 3", False, True)])
def test_changing_text_is_not_a_way_to_find_an_element(text, reading, replaced):
    from app.services.ai_agent.extraction import steady_selector

    async def describe(script, shown):
        assert shown == text
        return "td > a:nth-of-type(3)"
    page = SimpleNamespace(locator=lambda selector: SimpleNamespace(evaluate=describe))
    selector = asyncio.run(steady_selector(page, {"selector": f'a:text-is("{text}")', "text": text}, reading))
    assert (selector == "td > a:nth-of-type(3)") is replaced
    assert asyncio.run(steady_selector(page, {"selector": "#more", "text": text}, reading)) == "#more"
