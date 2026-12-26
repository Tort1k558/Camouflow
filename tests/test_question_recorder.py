"""An answer to a site is recorded before the action that caused the question."""
from types import SimpleNamespace

import pytest

from app.services.question_recorder import QuestionRecorder
from app.services.waiting_recorder import WaitingRecorder

LOAD = {"action": "wait_for_load_state"}


def recorder(*steps, kind=QuestionRecorder):
    made = kind()
    made.active, made.page = True, "page"
    for step in steps:
        made._append(dict(step))
    return made


def actions(made):
    return [step["action"] for step in made.steps[1:]]


@pytest.mark.parametrize("kind", [QuestionRecorder, WaitingRecorder])
def test_the_answer_goes_before_the_click(kind):
    made = recorder({"action": "goto"}, {"action": "click"}, kind=kind)
    made._asked(SimpleNamespace(type="confirm"))
    made.receive({"page": "page", "frame": None}, {"question": {"accepted": True, "reply": "Anna"}})
    assert actions(made) == ["goto", "answer_dialog", "click"] and [step["tag"] for step in made.steps] == ["Start", "Step1", "Step2", "Step3"]
    assert made.steps[2]["answer"] == "accept" and made.steps[2]["reply"] == "Anna" and made._questions == 0 and not made.warnings


def test_a_page_that_was_opened_by_the_click_does_not_come_between():
    made = recorder({"action": "goto"}, {"action": "click"}, LOAD)
    made.answered(False, "ignored")
    assert actions(made) == ["goto", "answer_dialog", "click", "wait_for_load_state"] and "reply" not in made.steps[2] and made.steps[2]["answer"] == "dismiss"


def test_what_cannot_be_replayed_is_told():
    made = recorder({"action": "goto"}, {"action": "click"})
    made.answered(True, "{{x}}")
    made.answered(True)
    assert actions(made).count("answer_dialog") == 1 and "reply" not in made.steps[2] and len(made.warnings) == 2
    empty = recorder()
    empty.answered(True)
    assert actions(empty) == [] and empty.warnings


def test_messages_and_other_pages_are_not_answers():
    made = recorder({"action": "goto"}, {"action": "click"})
    made._asked(SimpleNamespace(type="alert"))
    made.receive({"page": "another", "frame": None}, {"question": {"accepted": True}})
    assert made._questions == 0 and actions(made) == ["goto", "click"]


def test_the_browser_of_a_recording_waits_for_the_person():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app/ui/bridge/recorder.py").read_text(encoding="utf-8-sig")
    assert source.index("browser.person_present = True") < source.index("await browser.start()")
