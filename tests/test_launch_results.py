"""One table with the answers of every profile."""
import csv

import pytest

from app.services import launch_results
from app.storage import db

ID = "a" * 32


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")

    def job(profile, files, status="success", created=1.0, launch=ID, launched=5.0):
        root = tmp_path / "outputs/runs" / f"{profile}-{created}"
        for name, text in files.items():
            (root / "results").mkdir(parents=True, exist_ok=True)
            (root / "results" / name).write_text(text, encoding="utf-8")
        return {"profile": profile, "artifacts": str(root), "status": status, "created": created, "finished": created, "launch_id": launch, "launched": launched, "scenario": "S"}
    return job


def read(path):
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    return list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))


def test_lines_with_the_name_of_the_profile_are_joined(make):
    made = launch_results.collect([make("Ив;ан", {"in.csv": '\ufeff1;"Ив;ан";IN\n'}), make("B", {"in.csv": "\ufeff2;B;OUT\n"})])
    assert [path.name for path in made] == ["in.csv"] and read(made[0]) == [["1", "Ив;ан", "IN"], ["2", "B", "OUT"]]


def test_the_profile_is_added_where_the_scenario_did_not_write_it(make):
    made = launch_results.collect([make("A", {"p.csv": "34;x\n"}), make("B", {"p.csv": "12;x\n"})])
    assert read(made[0]) == [["A", "34", "x"], ["B", "12", "x"]]


def test_tables_keep_one_row_of_names(make):
    made = launch_results.collect([make("A", {"t.csv": "Name;Price\nLamp;34\n"}), make("B", {"t.csv": "Name;Price\nTable;50\n"})])
    assert read(made[0]) == [["Profile", "Name", "Price"], ["A", "Lamp", "34"], ["B", "Table", "50"]]


def test_other_files_are_put_side_by_side(make):
    made = launch_results.collect([make("A/../x", {"page.txt": "one"}), make("B", {"page.txt": "two"})])
    assert sorted(path.name for path in made) == ["page - A_.._x.txt", "page - B.txt"]
    assert all(path.is_relative_to(db.OUTPUTS_DIR / "launches" / ID) for path in made)


def test_a_repeated_run_replaces_the_failed_one_and_older_launches_are_left(make):
    old = make("A", {}, launch="b" * 32, launched=1.0)
    jobs = launch_results.newest([old, make("A", {}, "failed", 1.0), make("A", {"r.csv": "x\n"}, "success", 2.0), make("B", {}, "running"), {"profile": "C", "status": "success"}])
    assert {job["profile"]: job["status"] for job in jobs} == {"A": "success", "B": "running"}
    assert {key: launch_results.summary(jobs)[key] for key in ("total", "ready", "failed", "waiting")} == {"total": 2, "ready": 1, "failed": 0, "waiting": 1}


def test_a_strange_identifier_touches_nothing(make):
    assert launch_results.collect([make("A", {"x.csv": "1\n"}, launch="../../up")]) == [] and launch_results.collect([]) == []
    assert launch_results.summary([])["total"] == 0
