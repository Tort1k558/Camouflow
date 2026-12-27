from types import SimpleNamespace

import pytest

from app.ui.bridge import operations
from app.ui.bridge.operations import OperationsBridge


@pytest.fixture
def bridge(monkeypatch):
    queue = SimpleNamespace(paused=True, parallelism=3, jobs=[])
    queue.enqueue = lambda specs, due: queue.jobs.extend(specs)
    queue.configure = lambda parallelism, paused: (setattr(queue, "parallelism", parallelism), setattr(queue, "paused", paused))
    notes = []
    target = SimpleNamespace(queue=queue, _pending_python=None, _notify=notes.append, notes=notes, _workspace=lambda: "local",
                             scenarios=SimpleNamespace(_ensure_allowed=lambda role: True))
    session = object()
    monkeypatch.setattr(operations, "get_server_session", lambda: session)
    monkeypatch.setattr(operations.db, "db_get_setting", lambda key: "{}")
    monkeypatch.setattr(operations.db, "db_set_setting", lambda key, value: None)
    target._queued = lambda count: OperationsBridge._queued(target, count)

    def enqueue(names, scenario, when, policy, pool, inputs=None):
        if scenario == "missing":
            return False
        if scenario == "python":
            target._pending_python = ([{"profile": names}], 0, "digest", session, "local")
            return True
        queue.enqueue([{"profile": names}], 0)
        target._queued(1)
        return True

    target._enqueue = enqueue
    return target


def test_run_now_starts_a_paused_queue_and_keeps_the_limit(bridge):
    assert OperationsBridge.runNow(bridge, "A", "plain", "unchanged", "")
    assert not bridge.queue.paused and bridge.queue.parallelism == 3 and "Started" in bridge.notes[-1]


def test_add_to_queue_leaves_a_paused_queue_paused(bridge):
    assert OperationsBridge.addToQueue(bridge, "A", "plain", "", "unchanged", "")
    assert bridge.queue.paused and "press Resume" in bridge.notes[-1]


def test_failed_request_does_not_start_older_jobs(bridge):
    assert not OperationsBridge.runNow(bridge, "A", "missing", "unchanged", "")
    assert bridge.queue.paused
    OperationsBridge.addToQueue(bridge, "A", "plain", "", "unchanged", "")
    assert bridge.queue.paused


@pytest.mark.parametrize("approved", [True, False])
def test_python_scenario_starts_only_after_approval(bridge, approved):
    OperationsBridge.runNow(bridge, "A", "python", "unchanged", "")
    assert bridge.queue.paused and not bridge.queue.jobs
    OperationsBridge.approvePython(bridge, approved)
    assert bridge.queue.paused is not approved and len(bridge.queue.jobs) == int(approved)


def test_approval_of_a_queued_request_does_not_start_the_queue(bridge):
    OperationsBridge.runNow(bridge, "A", "python", "unchanged", "")
    OperationsBridge.approvePython(bridge, False)
    OperationsBridge.addToQueue(bridge, "A", "python", "", "unchanged", "")
    OperationsBridge.approvePython(bridge, True)
    assert bridge.queue.paused and len(bridge.queue.jobs) == 1
