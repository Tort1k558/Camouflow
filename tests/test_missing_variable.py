"""A misspelt variable used to become an empty text: the password field stayed empty and the task said Ready."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.steps import data, interaction, navigation
from app.services.steps.helpers import TemplateSteps


class Run(TemplateSteps):
    def __init__(self, **variables):
        self.variables, self.typed, self.page = variables, [], SimpleNamespace()

    async def _locate_element(self, step, wait=False):
        return object()

    async def _human_type(self, element, text, clear=True):
        self.typed.append(text)


def _method(module, name):
    return next(vars(value)[name] for value in vars(module).values() if isinstance(value, type) and name in vars(value))


@pytest.mark.parametrize("text", ["{{pasword}}", "Hello, {{pasword}}!"])
def test_typing_stops_and_names_the_variable(text):
    run = Run(password="x")
    result = asyncio.run(_method(interaction, "_action_type")(run, {"value": text}))
    assert "no variable pasword." in str(vars(result) if hasattr(result, "__dict__") else result) and run.typed == []


def test_an_empty_variable_is_a_choice():
    run = Run(note="", password="x")
    asyncio.run(_method(interaction, "_action_type")(run, {"value": "{{note}}{{ password }}"}))
    assert run.typed == ["x"]


def test_a_page_is_not_opened_with_a_hole_in_its_address(monkeypatch):
    opened = AsyncMock()
    monkeypatch.setattr(navigation, "open_page", opened)
    asyncio.run(_method(navigation, "_action_goto")(Run(), {"value": "https://a.example/{{item}}"}))
    assert not opened.called
    asyncio.run(_method(navigation, "_action_goto")(Run(item="5"), {"value": "https://a.example/{{item}}"}))
    assert opened.call_args.args[1] == "https://a.example/5"


def test_a_code_of_two_factor_sign_in_is_not_missing():
    assert Run()._lacking("{{2fa_code}}") == "" and Run()._lacking(None) == ""


@pytest.mark.parametrize("step", [{"value": "https://a.example/{{item}}"}, {"url": "https://a.example/", "headers": {"Authorization": "Bearer {{token}}"}}, {"url": "https://a.example/", "json": "{\"id\": \"{{item}}\"}"}])
def test_a_request_is_not_sent_with_a_hole(step):
    run = Run()
    run.context = SimpleNamespace(request=None)  # touching it would fail
    assert "no variable" in str(vars(asyncio.run(_method(data, "_action_http_request")(run, step))))


def test_a_tab_and_a_list_are_not_given_a_hole():
    run = Run()
    run.context = None
    assert "no variable item." in str(vars(asyncio.run(_method(navigation, "_action_new_tab")(run, {"value": "https://a.example/{{item}}"}))))
    assert "no variable country." in str(vars(asyncio.run(_method(interaction, "_action_select_option")(run, {"value": "{{country}}"}))))
