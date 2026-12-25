"""Events of a long queue stay cheap, and the files stay readable."""
import json
import time

from app.services.run_history import RunHistory
from app.services.run_queue import RunQueue

STEPS = [{"action": "click", "selector": f"#{n}", "note": "первая\nвторая"} for n in range(3)]


def queue(tmp_path, count=5):
    saves = []
    history = RunHistory(tmp_path / "history.json")
    real = history._save
    history._save = lambda: (saves.append(1), real())
    runs = RunQueue(tmp_path / "queue.json", lambda job, event: {}, finished=history.record, finished_many=history.record_many)
    runs.enqueue([{"profile": f"p{n}", "scenario": "S", "steps": STEPS, "workspace": "local"} for n in range(count)], time.time())
    return runs, history, saves


def test_the_file_has_one_run_per_line_and_is_read_back(tmp_path):
    runs, _, _ = queue(tmp_path)
    text = runs.path.read_text(encoding="utf-8")
    assert len(text.splitlines()) == 7 and json.loads(text)["jobs"] == runs.jobs
    assert RunQueue(runs.path, None).jobs == runs.jobs


def test_a_file_of_an_older_version_is_read(tmp_path):
    runs, _, _ = queue(tmp_path)
    runs.path.write_text(json.dumps({"version": 1, "parallelism": 3, "jobs": runs.jobs}, indent=2), encoding="utf-8")
    again = RunQueue(runs.path, None)
    assert again.parallelism == 3 and len(again.jobs) == 5


def test_a_snapshot_does_not_follow_later_changes(tmp_path):
    runs, _, _ = queue(tmp_path)
    before = runs.snapshot()
    before[0]["status"] = "mine"
    runs.cancel()
    assert runs.jobs[0]["status"] == "canceled" and before[1]["status"] == "queued"


def test_canceling_many_writes_the_history_once(tmp_path):
    runs, history, saves = queue(tmp_path, 40)
    runs.cancel()
    assert saves == [1] and len(history.list("local")) == 40 and all("steps" not in row for row in history.rows)
    runs.cancel()
    assert saves == [1]


def test_a_broken_history_does_not_stop_canceling(tmp_path):
    runs, history, _ = queue(tmp_path)

    def broken(_):
        raise OSError("disk full")
    runs.finished_many = broken
    runs.cancel()
    assert {job["status"] for job in runs.snapshot()} == {"canceled"}
