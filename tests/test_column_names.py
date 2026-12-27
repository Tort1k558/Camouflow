"""Names of columns: written once, joined once, never mistaken for an answer."""
import asyncio
import csv
import json
import logging
import time
from types import SimpleNamespace

import pytest

from app.services import launch_results, repeats
from app.services.steps import data
from app.services.steps.data import DataSteps
from app.storage import db

ID = "a" * 32


@pytest.fixture
def write(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(data, "OUTPUTS_DIR", tmp_path / "outputs")
    (tmp_path / "outputs").mkdir()

    def go(profile, *steps, run="1"):
        folder = tmp_path / "outputs/runs" / f"{profile}-{run}"
        folder.mkdir(parents=True)
        engine = SimpleNamespace(_apply_template=lambda text: text, _output_directory=tmp_path / "outputs", _run_artifact_dir=str(folder), logger=logging.getLogger("x"))
        for step in steps:
            asyncio.run(DataSteps._action_write_file(engine, step))
        return {"profile": profile, "artifacts": str(folder), "status": "success", "created": 1.0, "finished": time.time(), "launch_id": ID, "launched": 1.0, "scenario": "S", "repeat_id": ID}
    return go


def rows(path):
    return list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))


def step(value, columns="Time;Profile;State", name="s.csv"):
    return {"filename": name, "value": value, "columns": columns}


def test_the_heading_is_written_once_and_an_old_file_is_left_alone(write, tmp_path):
    (tmp_path / "outputs/old.csv").write_text("1;A;IN\n", encoding="utf-8")
    job = write("A", step("2;A;IN"), step("3;A;OUT"), step("2;A;IN", name="old.csv"))
    head = ["Time", "Profile", "State"]
    assert rows(tmp_path / "outputs/s.csv") == [head, ["2", "A", "IN"], ["3", "A", "OUT"]]
    assert rows(tmp_path / "outputs/old.csv") == [["1", "A", "IN"], ["2", "A", "IN"]]
    assert rows(tmp_path / "outputs/runs/A-1/results/s.csv")[0] == rows(tmp_path / "outputs/runs/A-1/results/old.csv")[0] == head
    assert job


def test_the_answers_of_all_profiles_have_one_heading(write):
    made = launch_results.collect([write("A", step("2026-12-27;A;IN")), write("B", step("2026-12-27;B;OUT"))])
    assert rows(made[0]) == [["Time", "Profile", "State"], ["2026-12-27", "A", "IN"], ["2026-12-27", "B", "OUT"]]


def test_the_profile_gets_a_name_of_its_column_too(write):
    made = launch_results.collect([write("A", step("34", "Price")), write("B", step("35", "Price"))])
    assert rows(made[0]) == [["Profile", "Price"], ["A", "34"], ["B", "35"]]


@pytest.mark.parametrize("value, columns", [("34;x", "Price;Page"), (json.dumps([{"Price": "34", "Page": "x"}]), "")])
def test_repeats_add_answers_and_not_headings(write, value, columns):
    for number in ("1", "2", "3"):
        repeats.keep(write("A", step(value, columns), run=number))
    table = rows(repeats.tables(ID)[0])
    assert table[0] == ["Time", "Profile", "Price", "Page"] and len(table) == 4 and all(row[1:] == ["A", "34", "x"] for row in table[1:])


def test_an_answer_that_looks_like_a_heading_is_not_lost(write):
    for number in ("1", "2"):
        repeats.keep(write("A", step("In stock;Blue", ""), step("Sold;Red", ""), run=number))
    assert [row[2:] for row in rows(repeats.tables(ID)[0])] == [["In stock", "Blue"], ["Sold", "Red"]] * 2


def test_text_files_have_no_columns(write, tmp_path):
    write("A", step("hello", "Time;Price", "note.txt"))
    assert (tmp_path / "outputs/note.txt").read_text(encoding="utf-8") == "hello\n"


def test_time_is_readable_for_people_and_unchanged_for_scripts(write, tmp_path):
    link = "https://a.test/2026-12-27-08-07-32"
    write("A", step(f'2026-12-27-08-07-32;A;"{link}"'), step(f"2026-12-27-08-07-33;A;{link}"))
    assert rows(tmp_path / "outputs/s.csv")[1][0] == "2026-12-27-08-07-32"
    shown = rows(tmp_path / "outputs/runs/A-1/results/s.csv")
    assert [row[0] for row in shown[1:]] == ["2026-12-27 08:07:32", "2026-12-27 08:07:33"] and all(row[2] == link for row in shown[1:])


def test_a_repeat_still_knows_that_the_time_is_there(write):
    repeats.keep(write("A", step("2026-12-27-08-07-32;34", "Time;Price")))
    assert rows(repeats.tables(ID)[0]) == [["Profile", "Time", "Price"], ["A", "2026-12-27 08:07:32", "34"]]
