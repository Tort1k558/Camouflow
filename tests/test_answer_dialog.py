"""A scenario answers a question only when it was told to."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.services.steps.dialogs import DialogSteps


class Dialog:
    def __init__(self, kind="confirm", message="Delete?"):
        self.type, self.message, self.default_value, self.answer = kind, message, "old", None

    async def accept(self, text=None):
        self.answer = ("ok", text)

    async def dismiss(self):
        self.answer = ("cancel", None)


class Run(DialogSteps):
    def __init__(self):
        self.listeners, self.variables, self.logger = [], {}, logging.getLogger("test")
        self.context = SimpleNamespace(on=lambda name, work: self.listeners.append(name))

    def _apply_template(self, text):
        return text.replace("{{who}}", "Ann")

    def tell(self, **step):
        return asyncio.run(self._action_answer_dialog(step))

    def ask(self, *args):
        dialog = Dialog(*args)
        asyncio.run(self._answer_site(dialog))
        return dialog.answer


def test_only_the_next_question_is_confirmed():
    run = Run()
    assert run.tell(answer="accept", to_var="q").status == "next"
    assert [run.ask(), run.ask()] == [("ok", None), ("cancel", None)] and run.variables == {"q": "Delete?"}
    run.tell()
    assert run.ask() == ("ok", None) and run.listeners == ["dialog"]


def test_the_engine_does_not_mix_up_the_fields(monkeypatch):
    """The engine fills common fields such as value and text from each other before a step runs."""
    from app.services.scenario_engine import ScenarioExecutor
    from app.services.step_form import FIELDS
    assert not {key for field in FIELDS["answer_dialog"] for key in field["keys"]} & {"value", "text"}
    assert issubclass(ScenarioExecutor, DialogSteps)


def test_all_questions_and_cancel():
    run = Run()
    run.tell(scope="all")
    assert [run.ask(), run.ask()] == [("ok", None)] * 2
    run.tell(answer="dismiss")
    assert run.ask() == ("cancel", None)


def test_text_and_messages():
    run = Run()
    run.tell(reply="Hi {{who}}")
    assert run.ask("alert") == ("cancel", None) and run.ask("beforeunload") == ("ok", None) and run.ask("prompt") == ("ok", "Hi Ann")
    run.tell()
    assert run.ask("prompt") == ("ok", "old")


@pytest.mark.parametrize("value", ["yes", "ACCEPT"])
def test_a_wrong_answer_stops_the_run(value):
    assert Run().tell(answer=value).status == "stop"
