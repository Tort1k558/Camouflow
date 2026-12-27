"""Results are shown as a table without Excel."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services import run_results, table_view
from app.storage import db
from app.ui.bridge.operations import OperationsBridge


@pytest.fixture
def make(tmp_path):
    def file(name, text):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path
    return file


@pytest.mark.parametrize("name, text, head, rows", [
    ("a.csv", "\ufeffName;Price\nLamp;34\n", ["Name", "Price"], [["Lamp", "34"]]),
    ("a.csv", "Name,Price\nLamp,34\n", ["Name", "Price"], [["Lamp", "34"]]),
    ("a.tsv", "Name\tPrice\nLamp\t3;4\n", ["Name", "Price"], [["Lamp", "3;4"]]),
    ("log.csv", "2026-12-27;Shop;IN\n2026-12-28;Shop;OUT;x\n", [], [["2026-12-27", "Shop", "IN", ""], ["2026-12-28", "Shop", "OUT", "x"]]),
    ("one.csv", "Lamp\n", [], [["Lamp"]]),
    ("d.json", json.dumps([{"Name": "Лампа", "Price": 34}, {"Name": "B", "More": None}]), ["Name", "Price", "More"], [["Лампа", "34", ""], ["B", "", ""]]),
    ("d.jsonl", '{"a": "1"}\n{"a": "2"}\n', ["a"], [["1"], ["2"]]),
    ("d.jsonl", '[{"a": "1"}]\n[{"a": "2"}]\n', ["a"], [["1"], ["2"]])])
def test_what_is_shown(make, name, text, head, rows):
    table = table_view.read(make(name, text))
    assert (table["head"], table["rows"], table["total"]) == (head, rows, len(rows))


@pytest.mark.parametrize("name, text", [("a.txt", "x"), ("a.json", "{}"), ("a.json", "[1]"), ("a.json", "broken"), ("a.csv", ""), ("a.jsonl", "")])
def test_other_files_open_as_before(make, name, text):
    assert table_view.read(make(name, text)) is None


def test_a_long_table_shows_its_newest_rows_and_the_whole_number(make):
    table = table_view.read(make("a.csv", "".join(f"{n};x\n" for n in range(table_view.ROWS + 5))))
    assert table["total"] == table_view.ROWS + 5 and len(table["rows"]) == table_view.ROWS and table["rows"][-1][0] == str(table_view.ROWS + 4)
    assert len(table_view.as_text(Path(table["path"])).splitlines()) == table_view.ROWS + 5  # the clipboard gets all of them


def test_the_clipboard_gets_cells_that_stay_in_their_places(make):
    assert table_view.as_text(make("a.csv", 'Name;Note\nLamp;"two\nlines\tand tab"\n')) == "Name\tNote\nLamp\ttwo lines and tab"


def test_only_results_are_opened_from_the_window(make, tmp_path, monkeypatch):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path / "outputs")
    outside = make("a.csv", "1;2\n")
    bridge = SimpleNamespace(_notify=Mock(), _open_outside=Mock())
    OperationsBridge.openTableFile(bridge, str(outside), False)
    OperationsBridge.copyTable(bridge, str(outside))
    assert not bridge._open_outside.called and bridge._notify.call_count == 1


def test_a_table_without_a_program_opens_in_notepad(make, monkeypatch):
    if run_results.os.name != "nt":
        pytest.skip("Windows")
    started = []
    monkeypatch.setattr(run_results, "_has_program", lambda path: False)
    monkeypatch.setattr(run_results.subprocess, "Popen", lambda command, **options: started.append(command))
    assert run_results.show([make("a.csv", "1;2\n")]) and started[0][0].endswith("notepad.exe")
