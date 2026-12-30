"""Only what did not work runs once more, and its answers join the same launch."""
from types import SimpleNamespace

from app.ui.bridge.operations import OperationsBridge


def job(number, status, **more):
    return {"id": str(number), "status": status, "profile": "Shop", "scenario": "T", "workspace": "local", "steps": [], "launch_id": "a" * 32, "launched": 1, "launch_item": f"u{number}", "launch_place": number, "artifacts": "old", "error": "x", **more}


def bridge(jobs, launch, allowed=True):
    asked, told = [], []
    queue = SimpleNamespace(snapshot=lambda: jobs, enqueue=lambda specs, due: asked.append(specs), configure=lambda many, paused: asked.append(paused), parallelism=2)
    it = SimpleNamespace(_launch=launch, queue=queue, scenarios=SimpleNamespace(_ensure_allowed=lambda role: allowed), _notify=told.append)
    it._failed_of_launch = lambda: OperationsBridge._failed_of_launch(it)
    return it, asked


def test_only_failed_and_canceled_runs_of_the_last_launch():
    jobs = [job(1, "success"), job(2, "failed"), job(3, "canceled"), job(4, "running"), job(5, "failed", launch_id="b" * 32)]
    it, asked = bridge(jobs, jobs[:4])
    assert OperationsBridge.retryFailed(it) is True
    assert [spec["launch_item"] for spec in asked[0]] == ["u2", "u3"] and asked[1] is False
    assert all(spec["launch_place"] and spec["launch_id"] == "a" * 32 and not {"id", "status", "error", "artifacts"} & set(spec) for spec in asked[0])


def test_nothing_to_repeat_or_not_allowed():
    done = [job(1, "success")]
    it, asked = bridge(done, done)
    assert OperationsBridge.retryFailed(it) is False and not asked
    failed = [job(1, "failed")]
    it, asked = bridge(failed, failed, allowed=False)
    assert OperationsBridge.retryFailed(it) is False and not asked
    it, asked = bridge([], failed)  # it has left the queue: the history does not keep the steps
    assert OperationsBridge.retryFailed(it) is False and not asked
