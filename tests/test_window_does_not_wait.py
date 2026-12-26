"""Actions that ask the server do not stop the window, and nothing is lost when the server refuses."""
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ui.bridge import scenarios as module
from app.ui.bridge.background import later
from app.ui.bridge.scenarios import ScenariosBridge


class Window:
    """Collects what comes from other threads; `run` does it, as the window would."""

    def __init__(self):
        self.calls, self.came = [], threading.Event()

    def emit(self, call):
        self.calls.append(call)
        self.came.set()

    def run(self):
        assert self.came.wait(5)
        self.came.clear()
        [call() for call in self.calls]
        self.calls.clear()


def test_the_answer_comes_to_the_window():
    window, got, caller = Window(), [], threading.get_ident()
    later(window.emit, lambda: got.append(threading.get_ident()) or 5, lambda value: got.append(value), got.append)
    window.run()
    assert got[0] != caller and got[1] == 5
    later(window.emit, Mock(side_effect=ValueError("no")), got.append, lambda text: got.append(("failed", text)))
    window.run()
    assert got[-1] == ("failed", "no")


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setattr(module, "server_enabled", lambda: True)
    window = Window()
    change = SimpleNamespace(session="s", steps=[1], description="d")
    bridge = SimpleNamespace(uiCall=window, window=window, change=change, _ensure_allowed=lambda role: True, _selected_name="Old", _selected_description="", _selected_step_index=0, _current_steps=[1],
                             _team_saves=SimpleNamespace(forget=lambda name: change, remember=Mock(), lock=threading.Lock()), _steps_model=Mock(), _emit_message=Mock(), refresh=Mock(),
                             _server_scenario_ids={"Old": "1"}, _scenario_cache=[SimpleNamespace(name="Old"), SimpleNamespace(name="New")], _delete_scenario=Mock(), _market_installed={("", "7"): "Old", ("", "8"): "New"}, _market_place=lambda identity: ("", identity))
    bridge._deleted = lambda name: ScenariosBridge._deleted(bridge, name)
    return bridge


def test_a_refused_deletion_keeps_the_scenario_and_its_last_change(desk):
    desk._delete_scenario.side_effect = RuntimeError("403: no")
    ScenariosBridge.deleteSelected(desk)
    desk.window.run()
    assert desk._selected_name == "Old" and len(desk._scenario_cache) == 2
    desk._team_saves.remember.assert_called_once_with("s", "Old", [1], "d")


def test_another_scenario_opened_meanwhile_stays_open(desk):
    ScenariosBridge.deleteSelected(desk)
    desk._selected_name, desk._current_steps = "New", [2]
    desk.window.run()
    assert desk._selected_name == "New" and desk._current_steps == [2] and [item.name for item in desk._scenario_cache] == ["New"]
    assert desk._market_installed == {("", "8"): "New"}  # the market offers to install the deleted one again


def test_install_pressed_twice_installs_once(desk):
    gate = threading.Event()
    public = SimpleNamespace(download_market_scenario=Mock(side_effect=lambda identity: gate.wait(5) and {}))
    desk._installing, desk._selected_market = False, {}
    desk.marketChanged = Mock()
    desk._server_client, desk._public_client, desk._list_scenarios = lambda: Mock(), lambda: public, lambda: []
    desk._valid_market_definition = lambda row: False
    for _ in range(2):
        ScenariosBridge.installMarketScenario(desk, "7")
    gate.set()
    desk.window.run()
    assert public.download_market_scenario.call_count == 1 and desk._installing is False
    assert desk._emit_message.call_args.args[0] == "Install failed: Invalid marketplace scenario"
