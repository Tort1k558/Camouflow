import copy

import pytest

from app.services import step_form
from app.services.ai_agent.templates import demo_scenario
from app.ui.bridge.scenarios import ACTION_OPTIONS, ScenariosBridge


def values(step):
    return {row["key"]: row["value"] for row in step_form.describe(step)}


@pytest.mark.parametrize("action", [action for _, action in ACTION_OPTIONS])
def test_every_action_has_a_form_that_keeps_its_default_step(action):
    assert action in step_form.FIELDS
    step = ScenariosBridge._default_step(None, action)
    original = copy.deepcopy(step)
    assert step_form.apply(step, values(step)) == original and step == original


def test_saving_the_demo_without_edits_changes_nothing():
    steps = demo_scenario()["steps"] if isinstance(demo_scenario(), dict) else demo_scenario()[1]
    for step in steps:
        assert step_form.apply(step, values(step)) == step


@pytest.mark.parametrize("step", [
    {"action": "click", "selector": "a", "selector_kind": "xp", "frame_selector": "#f", "click_delay_ms": 50, "tag": "T", "_pos": {"x": 1}},
    {"action": "compare", "from_var": "x", "operator": "==", "b": "1", "numeric": True, "next_success_step": "Yes", "next_error_step": "No"},
    {"action": "type", "selector": "#p", "value": "{{password}}", "required_variable": "password", "clear": False},
    {"action": "extract_text", "selector": "table", "format": "table", "to_var": "rows", "require_nonempty": True},
    {"action": "wait_element", "selector": "x", "state": "strange"},
    {"action": "http_request", "url": "https://a.example", "http_method": "post", "headers": {"A": "b"}},
    {"action": "something_new", "anything": [1, 2]},
])
def test_unusual_steps_survive_an_unrelated_edit(step):
    original = copy.deepcopy(step)
    edited = {**values(step), **({"timeout_ms": "5"} if "timeout_ms" in values(step) else {})}
    result = step_form.apply(step, edited)
    result.pop("timeout_ms", None)
    assert result == original


def test_edits_are_written_to_every_key_the_executor_reads():
    step = {"action": "goto", "url": "https://old.example", "value": "https://old.example"}
    result = step_form.apply(step, {**values(step), "url": " https://new.example ", "timeout_ms": "2,5"})
    assert result == {"action": "goto", "url": "https://new.example", "value": "https://new.example", "timeout_ms": 2500}


def test_a_cleared_field_is_removed_and_text_keeps_its_spaces():
    step = {"action": "type", "selector": "#a", "value": "x", "text": "x", "timeout_ms": 1000}
    result = step_form.apply(step, {**values(step), "value": "  two\nlines ", "timeout_ms": ""})
    assert result["value"] == result["text"] == "  two\nlines " and "timeout_ms" not in result


def test_zero_is_a_real_tab_number():
    step = {"action": "switch_tab", "tab_index": 0}
    assert values(step) == {"tab_index": "0"}
    assert step_form.apply(step, {"tab_index": "2"}) == {"action": "switch_tab", "tab_index": 2}
    assert step_form.apply({"action": "switch_tab", "tab_index": 2}, {"tab_index": "0"}) == step


@pytest.mark.parametrize("action,key,value", [("sleep", "seconds", "soon"), ("sleep", "seconds", "-1"), ("sleep", "seconds", "nan"),
                                              ("switch_tab", "tab_index", "1.5"), ("click", "timeout_ms", "x")])
def test_wrong_numbers_are_explained(action, key, value):
    with pytest.raises(ValueError, match="number"):
        step_form.apply({"action": action}, {key: value})


def test_edited_extra_settings_replace_the_old_ones():
    step = {"action": "click", "selector": "a", "frame_selector": "#f"}
    assert step_form.extra(step) == {"frame_selector": "#f"}
    assert step_form.apply(step, values(step), {"force": True}) == {"action": "click", "selector": "a", "force": True}


@pytest.mark.parametrize("step,text", [
    ({"action": "compare", "left_var": "price", "op": "lt", "value": "100"}, "price is less than 100"),
    ({"action": "compare", "from_var": "price", "operator": "empty", "value": "100"}, "price is empty"),
    ({"action": "sleep", "seconds": 2.5}, "2.5 s"), ({"action": "goto", "url": "https://a.example"}, "https://a.example"),
])
def test_step_cards_say_what_the_step_does(step, text):
    assert ScenariosBridge._subtitle_for_step(None, step) == text
