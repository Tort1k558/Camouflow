"""The editor shows the order in which the engine really goes."""
from types import SimpleNamespace

from app.ui.bridge.scenarios import ScenariosBridge


def order(*steps):
    bridge = SimpleNamespace(_current_steps=[{"tag": f"S{n}", **step} for n, step in enumerate(steps)])
    return [ScenariosBridge._follows(bridge, n) for n in range(len(steps))]


def test_the_plain_order():
    assert order({"action": "start"}, {"action": "goto"}, {"action": "click"}) == ["S1", "S2", ""]


def test_where_the_engine_does_not_go_on():
    assert order({"action": "end"}, {"action": "goto", "_no_default_links": True}, {"action": "log"}) == ["", "", ""]


def test_a_link_of_a_person_replaces_it_only_when_its_step_exists():
    assert order({"next_success_step": "S2"}, {"next_success_step": "gone"}, {}) == ["", "S2", ""]


def board(steps, columns=3):
    bridge = SimpleNamespace(_current_steps=steps, _columns=columns, _float_or=ScenariosBridge._float_or, _is_error_target=lambda index: False, _ensure_allowed=lambda role: True, _save_current=lambda: None)
    bridge._place = lambda index: ScenariosBridge._place(bridge, index)
    return bridge, lambda: [bridge._place(index) for index in range(len(steps))]


def test_cards_stand_in_rows_until_one_is_moved():
    bridge, places = board([{}, {}, {}, {}], columns=2)
    before = places()
    assert before == [(48, 60), (338, 60), (48, 210), (338, 210)]
    ScenariosBridge.setStepPosition(bridge, 1, 500, 90)
    bridge._columns = 4  # another window: a scenario that a person has arranged does not change
    assert places() == [before[0], (500, 90), before[2], before[3]]


def test_an_arranged_scenario_of_an_older_version_stays():
    _, places = board([{}, {"_pos": {"x": 10, "y": 20}}, {}])
    assert places() == [(48, 170), (10, 20), (628, 170)]
