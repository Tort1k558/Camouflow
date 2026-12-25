"""Questions of a site wait for the person, and only for the person."""
from types import SimpleNamespace

import pytest

from app.core.browser_interface import BrowserInterface


@pytest.mark.parametrize("present, expected", [(True, ["dialog"]), (False, [])])
def test_who_answers(present, expected):
    heard = []
    fake = SimpleNamespace(person_present=present, context=SimpleNamespace(on=lambda name, _: heard.append(name)))
    BrowserInterface._leave_dialogs_to_person(fake)
    assert heard == expected


def test_scenarios_answer_by_themselves_as_before():
    from app.services.scenario_engine import ScenarioExecutor
    assert BrowserInterface.person_present is False and getattr(ScenarioExecutor, "person_present", False) is False
