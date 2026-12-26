"""The button that opens what a run has made."""
import pytest

from app.services import run_results
from app.storage import db


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")
    run_results._count.cache_clear()
    folder = tmp_path / "outputs" / "runs" / "a"
    (folder / "results").mkdir(parents=True)
    (folder / "trace.zip").write_bytes(b"x")
    return folder


def test_only_results_are_counted_and_once(run):
    job = {"artifacts": str(run), "finished": 5.0}
    assert run_results.count(job) == 0 and run_results.count({"artifacts": str(run)}) == 0 and run_results.count({}) == 0
    (run / "results" / "a.json").write_text("{}")
    assert run_results.count({**job, "finished": 6.0}) == 1 and run_results.count(job) == 0


def test_nothing_outside_of_the_outputs(run, tmp_path):
    other = tmp_path / "elsewhere" / "results"
    other.mkdir(parents=True)
    (other / "a.json").write_text("{}")
    assert run_results.files(str(other.parent)) == [] and run_results.files("") == []


@pytest.mark.parametrize("name, how", [("a.json", "notepad"), ("a.CSV", "open"), ("a.exe", "folder"), ("a.bat", "folder"), ("a.html", "folder"), ("a", "folder")])
def test_a_program_is_never_started(run, name, how):
    (run / "results" / name).write_text("x")
    assert run_results.way(run_results.files(str(run))) == (how, (run / "results" / name).resolve())


def test_several_files_open_their_folder(run):
    for name in ("a.json", "b.json"):
        (run / "results" / name).write_text("x")
    assert run_results.way(run_results.files(str(run))) == ("open", (run / "results").resolve())


def test_notepad_does_not_hold_the_folder_of_the_program(run, monkeypatch):
    if run_results.os.name != "nt":
        pytest.skip("Notepad is a part of Windows")
    started = []
    monkeypatch.setattr(run_results.subprocess, "Popen", lambda command, **options: started.append((command, options)))
    (run / "results" / "a.json").write_text("{}")
    assert run_results.show(run_results.files(str(run))) and started[0][0][1].endswith("a.json") and started[0][1]["cwd"] == run.anchor
