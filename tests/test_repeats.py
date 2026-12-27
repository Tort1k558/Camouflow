"""Tasks that repeat: when they start, when they do not, and their table."""
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services import repeats
from app.services.run_history import REPEAT_ROWS, RunHistory
from app.services.run_queue import RunQueue
from app.storage import db
from app.ui.bridge.operations import OperationsBridge

STEPS = [{"action": "start", "tag": "Start", "_required_inputs": ["page"], "_input_labels": {"page": "Page"}}, {"action": "goto", "tag": "Open", "url": "{{page}}"}]


def test_after_a_night_there_is_one_run_and_the_grid_is_kept(tmp_path):
    store = repeats.Repeats(tmp_path / "repeats.json")
    row = store.add("local", "S", ["A"], {}, 60)
    start = row["next"]
    assert [item["id"] for item in store.due("local", start + 1)] == [row["id"]] and store.due("team", start + 1) == []
    store.done(row["id"], start + 9.5 * 3600, True)
    again = repeats.Repeats(tmp_path / "repeats.json").rows[0]
    assert again["next"] == pytest.approx(start + 10 * 3600) and store.due("local", start + 9.6 * 3600) == []


def test_wrong_intervals_and_too_many_are_refused(tmp_path):
    store = repeats.Repeats(tmp_path / "repeats.json")
    with pytest.raises(ValueError, match="how often"):
        store.add("local", "S", ["A"], {}, 1)
    for _ in range(repeats.LIMIT):
        store.add("local", "S", ["A"], {}, 60)
    with pytest.raises(ValueError, match="Stop one first"):
        store.add("local", "S", ["A"], {}, 60)


@pytest.fixture
def desk(tmp_path):
    scenario = SimpleNamespace(name="S", steps=STEPS, description="")
    scenarios = SimpleNamespace(_ensure_allowed=lambda role: True, _get_scenario=lambda name: scenario if name == "S" else None, _validate_scenario=lambda row: "", _list_scenarios=lambda: [scenario])
    bridge = SimpleNamespace(scenarios=scenarios, queue=RunQueue(tmp_path / "queue.json", Mock()), repeating=repeats.Repeats(tmp_path / "repeats.json"), _workspace=lambda: "local", _notify=Mock(),
                             _accounts=lambda: [{"name": "A"}, {"name": "B"}], profiles=SimpleNamespace(_live_browsers={}, _pending_starts={}), changed=Mock(), _python_approved=lambda digest: False, _connection=Mock(lost=Mock(return_value=False)))
    bridge._repeat_specs = lambda row: OperationsBridge._repeat_specs(bridge, row)
    bridge._tick_repeats = lambda: OperationsBridge._tick_repeats(bridge)
    return bridge


def wake(desk):
    for row in desk.repeating.rows:
        row["next"] = time.time() - 1
    desk._tick_repeats()


def test_the_first_run_starts_at_once_and_old_ones_do_not_fill_the_queue(desk):
    assert OperationsBridge.add_repeat(desk, ["A", "B"], "S", {"page": "x"}, 60) is True
    assert [job["profile"] for job in desk.queue.jobs] == ["A", "B"] and desk.queue.paused is False
    for job in desk.queue.jobs:
        job["status"] = "success"
    first = {job["id"] for job in desk.queue.jobs}
    wake(desk)
    assert len(desk.queue.jobs) == 2 and not first & {job["id"] for job in desk.queue.jobs}


def test_an_unfinished_run_is_not_doubled(desk):
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "x"}, 60)
    wake(desk)
    assert len(desk.queue.jobs) == 1 and "had not finished" in desk.repeating.rows[0]["note"]


def test_a_profile_that_a_person_uses_is_left_alone(desk):
    desk.profiles._live_browsers = {"A": object()}
    OperationsBridge.add_repeat(desk, ["A", "B"], "S", {"page": "x"}, 60)
    assert [job["profile"] for job in desk.queue.jobs] == ["B"] and "was open" in desk.repeating.rows[0]["note"]


def test_paused_work_of_the_person_is_not_started(desk):
    desk.queue.enqueue([{"profile": "B", "scenario": "Mine", "workspace": "local"}], 0)
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "x"}, 60)
    assert [job["scenario"] for job in desk.queue.jobs] == ["Mine"] and desk.queue.paused is True


@pytest.mark.parametrize("names, scenario, inputs", [(["gone"], "S", {"page": "x"}), (["A"], "Other", {"page": "x"}), (["A"], "S", {"page": ""})])
def test_what_is_wrong_is_told_at_once(desk, names, scenario, inputs):
    assert OperationsBridge.add_repeat(desk, names, scenario, inputs, 60) is False
    assert desk.repeating.rows == [] and desk._notify.called


def test_the_table_grows_and_opens_as_a_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")
    for number, text in enumerate(("2026-12-27-05-00-00;34;x", "35")):
        root = tmp_path / f"outputs/runs/{number}"
        (root / "results").mkdir(parents=True)
        (root / "results/prices.csv").write_text("\ufeff" + text + "\n", encoding="utf-8")
        repeats.keep({"repeat_id": "a" * 32, "status": "success", "profile": "Лавка", "artifacts": str(root), "finished": time.time()})
    repeats.keep({"repeat_id": "a" * 32, "status": "failed", "profile": "Лавка", "artifacts": str(root)})
    made = repeats.copies("a" * 32)
    lines = made[0].read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "Лавка;2026-12-27-05-00-00;34;x" and lines[1].endswith(";Лавка;35") and len(lines) == 2
    assert made[0].parent.name == "shown" and len(repeats.tables("a" * 32)) == 1
    with pytest.raises(ValueError):
        repeats.folder("../up")


def test_repeating_runs_do_not_push_out_the_history(tmp_path):
    history = RunHistory(tmp_path / "history.json")
    history.record({"id": "mine", "workspace": "local", "status": "success"})
    for number in range(REPEAT_ROWS + 15):
        history.record({"id": str(number), "workspace": "local", "status": "success", "repeat_id": "a" * 32})
    assert len(history.rows) == REPEAT_ROWS + 1 and history.get("mine") and history.get(str(REPEAT_ROWS + 14)) and not history.get("0")


def test_news_stay_until_the_table_is_opened(desk, tmp_path):
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "x"}, 60)
    row = desk.repeating.rows[0]["id"]
    OperationsBridge._keep_news(desk, row, "A: 29")
    assert repeats.Repeats(tmp_path / "repeats.json").rows[0]["news"] == "A: 29"
    desk.repeating.done(row, time.time(), True)
    assert desk.repeating.rows[0]["news"] == "A: 29"
    desk.repeating.seen(row)
    assert repeats.Repeats(tmp_path / "repeats.json").rows[0]["news"] == ""


def test_a_failed_run_is_told_until_the_next_one_starts(desk):
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "x"}, 60)
    row = desk.repeating.rows[0]["id"]
    desk.uiCall = SimpleNamespace(emit=lambda call: call())
    desk.answerChanged, desk.repeatFailed, desk.history = Mock(), Mock(), Mock(record=Mock(return_value=[]))
    desk._keep_failure = lambda *a: OperationsBridge._keep_failure(desk, *a)
    job = {**desk.queue.jobs[0], "status": "failed", "error": "Proxy does not answer"}
    OperationsBridge._job_finished(desk, job)
    assert (desk.repeating.rows[0]["failed_in"], desk.repeating.rows[0]["failed_why"]) == ("A", "Proxy does not answer") and not desk.answerChanged.emit.called
    desk.repeating.done(row, time.time(), False, "Skipped once where the profile was open")
    assert desk.repeating.rows[0]["failed_in"] == "A"  # nothing has run since
    desk.repeating.done(row, time.time(), True)
    assert desk.repeating.rows[0]["failed_in"] == ""


def test_a_repeat_is_changed_in_place(desk, tmp_path):
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "old"}, 60)
    row = desk.repeating.rows[0]["id"]
    desk.repeating.failed(row, "A", "gone")
    assert OperationsBridge.change_repeat(desk, row, ["A", "B"], {"page": "new"}, 180) is True
    saved = repeats.Repeats(tmp_path / "repeats.json").rows
    assert len(saved) == 1 and saved[0]["id"] == row and saved[0]["profiles"] == ["A", "B"] and saved[0]["inputs"] == {"page": "new"} and saved[0]["minutes"] == 180
    assert not saved[0]["failed_in"] and not saved[0]["failing"]
    active = [(job["profile"], job["inputs"]["page"]) for job in desk.queue.jobs if job["status"] == "queued"]
    assert active == [("A", "new"), ("B", "new")]  # what waited with the old address is gone


@pytest.mark.parametrize("names, inputs, minutes", [(["gone"], {"page": "x"}, 60), (["A"], {"page": ""}, 60), (["A"], {"page": "x"}, 7)])
def test_a_wrong_change_leaves_the_repeat_as_it_was(desk, names, inputs, minutes):
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "old"}, 60)
    before = dict(desk.repeating.rows[0])
    assert OperationsBridge.change_repeat(desk, before["id"], names, inputs, minutes) is False
    assert desk.repeating.rows == [before] and OperationsBridge.change_repeat(desk, "b" * 32, ["A"], {"page": "x"}, 60) is False


@pytest.mark.parametrize("name, wrote, wanted", [("p.csv", "2026-12-27 10:00;A;34\n", "34"), ("p.csv", None, repeats.NOTHING), ("page.txt", None, ""), ("page.txt", "text", "")])
def test_the_last_check_is_told_as_it_was(tmp_path, monkeypatch, name, wrote, wanted):
    from types import SimpleNamespace
    monkeypatch.setattr(repeats.db, "OUTPUTS_DIR", tmp_path / "outputs")
    artifacts = tmp_path / "outputs/runs/one"
    (artifacts / "results").mkdir(parents=True)
    if wrote:
        (artifacts / "results" / name).write_text(wrote, encoding="utf-8")
    job = {"repeat_id": "a" * 32, "profile": "A", "artifacts": str(artifacts), "status": "success", "finished": 1.0}
    repeats.keep(job)
    assert repeats.answer_of(job, SimpleNamespace(steps=[{"action": "write_file", "filename": name}])) == wanted
    assert repeats.answer_of({**job, "artifacts": ""}, None) == ""


def test_the_time_of_a_check_is_kept_and_a_change_begins_anew(tmp_path):
    store = repeats.Repeats(tmp_path / "r.json")
    row = store.add("local", "S", ["A"], {}, 60)["id"]
    store.worked(row, "A", 5.0, "34")
    assert (store.rows[0]["checked"], store.rows[0]["answer"]) == (5.0, "34") and repeats.Repeats(tmp_path / "r.json").rows == store.rows
    store.change(row, ["A"], {}, 60)
    assert not store.rows[0]["checked"] and not store.rows[0]["answer"]
    store.worked("b" * 32, "A", 5.0, "34")  # stopped while it ran
    assert len(store.rows) == 1


def test_without_internet_a_task_waits_and_then_runs(desk):
    desk._connection.lost.return_value = True
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "https://shop.example/"}, 60)
    OperationsBridge._tick_repeats(desk)
    assert not desk.queue.jobs and "internet" in desk.repeating.rows[0]["note"]
    desk._connection.lost.return_value = False
    OperationsBridge._tick_repeats(desk)
    assert len(desk.queue.jobs) == 1 and not desk.repeating.rows[0]["note"]


def test_a_site_in_the_local_network_does_not_wait(desk):
    desk._connection.lost.return_value = True
    OperationsBridge.add_repeat(desk, ["A"], "S", {"page": "http://192.168.1.5/"}, 60)
    assert len(desk.queue.jobs) == 1
