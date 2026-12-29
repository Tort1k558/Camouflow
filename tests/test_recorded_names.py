"""Recorded steps are told in the words that a person has seen, and secrets are not among them."""
from app.services.question_recorder import MENU_SCRIPT, NAMED_SCRIPT
from app.services.scenario_recorder import RECORDER_SCRIPT
from app.services.task_inputs import recording_candidates
from app.services.waiting_recorder import WaitingRecorder
from app.ui.bridge.recorder import RecorderBridge


def detail(**step):
    return RecorderBridge._detail(step)


def test_the_page_gets_the_script_with_names():
    assert "seen(el)" in NAMED_SCRIPT and "words(el.labels[0])" in NAMED_SCRIPT and "const words" in NAMED_SCRIPT  # the pinned script still has these places
    assert NAMED_SCRIPT.count("const selector = el =>") == RECORDER_SCRIPT.count("const selector = el =>") == 1 and MENU_SCRIPT in WaitingRecorder.PAGE_SCRIPT


def test_words_of_the_site_and_of_the_program():
    assert detail(action="click", selector="#go", field_label="Find") == {"own": False, "detail": "Find"}
    assert detail(action="type", value="lamp", field_label="Search") == {"own": False, "detail": "Search: lamp"}
    assert detail(action="type", value="{{password}}", field_label="Password", required_variable="password") == {"own": True, "detail": "From the profile variable password"}
    assert detail(action="click", selector="#go") == {"own": False, "detail": "#go"}


def test_labels_of_the_site_are_not_translated():
    rows = recording_candidates([{"action": "goto", "url": "https://a.test"}, {"action": "type", "value": "lamp", "field_label": "Search"}])
    assert [(row["label"], row["own"]) for row in rows] == [("Website URL", True), ("Search", False)]
