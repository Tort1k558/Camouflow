"""A number that could not be read is told, and is not the answer "no"."""
from app.services.scenario_engine import _told_when_unread

STEPS = [{"action": "start"}, {"action": "compare", "next_error_step": "Finish"}, {"action": "compare", "next_error_step": "Next item"}, {"action": "goto", "next_error_step": "Finish"},
         {"action": "extract_text"}, {"action": "end"}]
TAGS = {"Finish": 5, "Next item": 4}


def test_a_comparison_does_not_end_quietly():
    assert _told_when_unread(STEPS[1], STEPS, TAGS)["next_error_step"] == ""
    assert STEPS[1]["next_error_step"] == "Finish"  # the scenario itself is not changed


def test_a_loop_and_other_steps_go_where_they_did():
    assert _told_when_unread(STEPS[2], STEPS, TAGS) is STEPS[2]
    assert _told_when_unread(STEPS[3], STEPS, TAGS) is STEPS[3]
    assert _told_when_unread({"action": "compare"}, STEPS, TAGS) == {"action": "compare"}
