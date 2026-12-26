"""Results that a person opens in Excel."""
import asyncio
import csv
import json
import logging
from types import SimpleNamespace

import pytest

from app.services.steps import data, tables

ROWS = [{"Название": "Лампа; белая", "Цена": "34"}, {"Название": 'Стол "Дуб"', "Цена": "+7 900 123-45-67", "Ссылка": "=HYPERLINK(1)"}]


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "OUTPUTS_DIR", tmp_path / "outputs")
    fake = SimpleNamespace(_apply_template=lambda text: text, _output_directory=tmp_path / "outputs", _run_artifact_dir=str(tmp_path / "outputs/runs/1"), logger=logging.getLogger("test"))
    fake.write = lambda name, value: asyncio.run(data.DataSteps._action_write_file(fake, {"filename": name, "value": value}))
    fake.main, fake.own = (lambda name: tmp_path / "outputs" / name), (lambda name: tmp_path / "outputs/runs/1/results" / name)
    return fake


def read(path):
    return list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))


def test_a_table_becomes_rows_and_columns(run):
    run.write("goods.csv", json.dumps(ROWS, ensure_ascii=False))
    want = [["Название", "Цена", "Ссылка"], ["Лампа; белая", "34", ""], ['Стол "Дуб"', "+7 900 123-45-67", "'=HYPERLINK(1)"]]
    assert read(run.own("goods.csv")) == want and read(run.main("goods.csv")) == want


def test_only_the_file_for_the_person_has_the_mark(run):
    run.write("words.csv", "привет;мир")
    run.write("words.csv", "ещё;раз")
    assert run.own("words.csv").read_bytes().startswith(b"\xef\xbb\xbf") and run.own("words.csv").read_bytes().count(b"\xef\xbb\xbf") == 1
    assert run.main("words.csv").read_text(encoding="utf-8") == "привет;мир\nещё;раз\n"


def test_the_second_page_does_not_repeat_the_columns(run):
    for page in range(2):
        run.write("goods.csv", json.dumps([{"a": str(page)}]))
    assert read(run.main("goods.csv")) == read(run.own("goods.csv")) == [["a"], ["0"], ["1"]]
    run.write("goods.csv", json.dumps([{"b": "x"}]))
    assert read(run.main("goods.csv"))[-2:] == [["b"], ["x"]]


@pytest.mark.parametrize("name, value", [("rows.jsonl", '[{"a": "1"}]'), ("notes.csv", '[{"a": broken'), ("list.csv", "[1, 2]"), ("text.txt", "привет")])
def test_everything_else_is_written_as_before(run, name, value):
    run.write(name, value)
    assert run.main(name).read_text(encoding="utf-8") == value + "\n"
    assert run.own(name).read_text(encoding="utf-8-sig") == value + "\n"


@pytest.mark.parametrize("text, safe", [("-12,5", "-12,5"), ("+48 (22) 100", "+48 (22) 100"), ("-cmd|' /C calc'!A0", "'-cmd|' /C calc'!A0"), ("@SUM(1)", "'@SUM(1)"), ("a=b", "a=b"), (None, ""), (5, "5")])
def test_text_of_a_site_is_never_a_formula(text, safe):
    assert tables._cell(text) == safe
