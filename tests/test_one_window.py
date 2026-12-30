"""A list of pages goes through one window, and every page still has a run and a result of its own."""
import threading
import time

import pytest

from app.services.run_queue import RunQueue
from app.services.task_inputs import one_window

SPEC = {"profile": "P", "scenario": "T", "workspace": "w", "steps": [], "policy": "unchanged", "launch_id": "a" * 32}


def queue_of(tmp_path, runner, items=("u1", "u2", "u3"), **changes):
    told = []
    queue = RunQueue(tmp_path / "queue.json", runner, finished=lambda job: told.append((job.get("launch_item"), job["status"])))
    queue.enqueue([{**SPEC, "launch_item": item, "launch_place": place, **changes} for place, item in enumerate(items)], 0)
    queue.paused = False
    return queue, told


def settle(queue, sec=5):
    end = time.monotonic() + sec
    while time.monotonic() < end and (queue._active or any(job["status"] == "queued" for job in queue.jobs)):
        queue.tick()
        time.sleep(0.01)
    return [job["status"] for job in queue.snapshot()]


def test_one_worker_walks_the_whole_list(tmp_path):
    windows = []

    def runner(job, cancel):
        windows.append([job["launch_item"]])
        while (following := queue.hand_over(job["id"], {"status": "success", "error": "", "artifacts": "of " + job["launch_item"]})) is not None:
            windows[-1].append(following["launch_item"])
            job = following
        return {"status": "success", "error": "", "artifacts": "of " + job["launch_item"]}
    queue, told = queue_of(tmp_path, runner)
    assert settle(queue) == ["success"] * 3 and windows == [["u1", "u2", "u3"]]
    assert told == [("u1", "success"), ("u2", "success"), ("u3", "success")]
    assert [job["artifacts"] for job in queue.snapshot()] == ["of u1", "of u2", "of u3"]
    assert not queue._active and not queue._workers and not queue._handed


def test_a_failure_belongs_to_its_page_and_the_rest_goes_on(tmp_path):
    windows = []

    def runner(job, cancel):
        windows.append(job["launch_item"])
        if job["launch_item"] == "u1":
            queue.hand_over(job["id"], {"status": "success"})
            raise RuntimeError("no price here")  # on the second page
        return {"status": "success"}
    queue, told = queue_of(tmp_path, runner)
    assert settle(queue) == ["success", "failed", "success"] and windows == ["u1", "u3"]
    assert queue.snapshot()[1]["error"] == "no price here" and told[1] == ("u2", "failed")


def test_cancel_stops_the_page_that_is_open_now(tmp_path):
    reached = threading.Event()

    def runner(job, cancel):
        if job["launch_item"] == "u1":
            following = queue.hand_over(job["id"], {"status": "success"})
            reached.set()
            assert cancel.wait(5)
            assert queue.hand_over(following["id"], {"status": "success"}) is None
        return {"status": "success"}
    queue, _ = queue_of(tmp_path, runner)
    queue.tick()
    assert reached.wait(5)
    queue.cancel(queue.jobs[1]["id"])
    assert settle(queue) == ["success", "canceled", "success"]


@pytest.mark.parametrize("change", [{"profile": "Q"}, {"launch_id": "b" * 32}, {"workspace": "x"}, {"due": time.time() + 900}])
def test_only_the_same_list_and_profile_go_on(tmp_path, change):
    queue, _ = queue_of(tmp_path, lambda job, cancel: {})
    queue._active[queue.jobs[0]["id"]] = threading.Event()
    queue.jobs[0]["status"] = "running"
    assert queue.has_follower(queue.jobs[0]["id"])  # before the change they do go on
    for job in queue.jobs[1:]:
        job.update(change)
    assert not queue.has_follower(queue.jobs[0]["id"]) and queue.hand_over(queue.jobs[0]["id"], {"status": "success"}) is None


def test_a_pause_and_a_failure_do_not_go_on(tmp_path):
    queue, _ = queue_of(tmp_path, lambda job, cancel: {})
    first = queue.jobs[0]["id"]
    queue._active[first] = threading.Event()
    queue.jobs[0]["status"] = "running"
    assert queue.hand_over(first, {"status": "failed"}) is None
    queue.paused = True
    assert queue.hand_over(first, {"status": "success"}) is None and queue.jobs[1]["status"] == "queued"


def test_steps_that_remember_something_open_a_new_window():
    job = {**SPEC, "launch_item": "u1", "steps": [{"action": "start"}, {"action": "goto"}, {"action": "extract_text"}, {"action": "write_file"}]}
    assert one_window(job)
    for change in ({"launch_item": ""}, {"policy": "next"}, {"debug": True}, {"steps": [*job["steps"], {"action": "set_var"}]}, {"steps": [*job["steps"], {"action": "python"}]}):
        assert not one_window({**job, **change})


@pytest.mark.parametrize("hold", [True, False])
def test_the_end_step_leaves_the_window_only_to_the_next_page(hold):
    import asyncio
    import logging
    from types import SimpleNamespace

    from app.services.steps import flow

    closed = []

    async def note(*args, **kwargs):
        closed.append(kwargs)
    owner = next(value for value in vars(flow).values() if isinstance(value, type) and "_action_end" in vars(value))
    runner = SimpleNamespace(hold_window=hold, profile_name="P", logger=logging.getLogger("test"), stop_run_capture=note, close=note)
    assert asyncio.run(owner._action_end(runner, {})).status == "end"
    assert bool(closed) is not hold
