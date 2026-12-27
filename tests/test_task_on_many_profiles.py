"""One task with the same inputs on several profiles, started at once."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ui.bridge.operations import OperationsBridge
from app.ui.bridge.tasks import TasksBridge

STEPS = [{"action": "start", "tag": "Start", "_required_inputs": ["page_url"], "_input_labels": {"page_url": "Page address"}}, {"action": "goto", "tag": "Open", "url": "{{page_url}}"}]


@pytest.fixture
def desk():
    scenario = SimpleNamespace(name="Check", steps=STEPS, description="")
    scenarios = SimpleNamespace(_ensure_allowed=lambda role: True, _get_scenario=lambda name: scenario, _validate_scenario=lambda row: "", _list_scenarios=lambda: [scenario])
    bridge = SimpleNamespace(scenarios=scenarios, queue=Mock(parallelism=2, paused=True), _accounts=lambda: [{"name": "A"}, {"name": "B"}, {"name": "C"}], _workspace=lambda: "local",
                             _names=OperationsBridge._names, _debug_enabled=False, _pending_python=None, _notify=Mock(), _python_approved=lambda digest: True)
    bridge._enqueue = lambda *args, **more: OperationsBridge._enqueue(bridge, *args, **more)
    bridge._queued = lambda count: OperationsBridge._queued(bridge, count)
    bridge._run_at_once = lambda *args, **more: OperationsBridge._run_at_once(bridge, *args, **more)
    return bridge


def test_every_profile_gets_its_own_copy_of_the_inputs_and_the_queue_runs(desk):
    assert OperationsBridge.run_task(desk, ["A", "C"], "Check", {"page_url": "https://shop.test"}) is True
    specs = desk.queue.enqueue.call_args.args[0]
    assert [(row["profile"], row["inputs"]) for row in specs] == [("A", {"page_url": "https://shop.test"}), ("C", {"page_url": "https://shop.test"})]
    assert specs[0]["inputs"] is not specs[1]["inputs"]
    desk.queue.configure.assert_called_once_with(2, False)


@pytest.mark.parametrize("names, inputs", [([], {"page_url": "x"}), (["A", "gone"], {"page_url": "x"}), (["A", "B"], {"page_url": " "}), (["A"], {})])
def test_nothing_starts_when_something_is_missing(desk, names, inputs):
    assert OperationsBridge.run_task(desk, names, "Check", inputs) is False
    desk.queue.enqueue.assert_not_called()
    desk.queue.configure.assert_not_called()


def test_a_task_that_changed_meanwhile_is_not_run():
    page = SimpleNamespace(_ready=lambda: False, operations=Mock(), _selected="Check")
    assert TasksBridge.runOn(page, ["A"], {}) is False and not page.operations.run_task.called
