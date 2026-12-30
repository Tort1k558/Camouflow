"""A recorded task takes texts and tables from pages."""
import asyncio
import csv
import io
import json
from types import SimpleNamespace

import pytest

from app.services.question_recorder import MENU_SCRIPT, NAMED_SCRIPT, QuestionRecorder
from app.services.saving_menu import WORDS, Saved, columns_of, with_menu, with_names
from app.services.waiting_recorder import WaitingRecorder
from app.ui.bridge.recorder import RecorderBridge


def recorder(words=None):
    made = QuestionRecorder()
    made.speak(words or {})
    page = SimpleNamespace(main_frame=object(), context=SimpleNamespace(remove_listener=lambda *a: None), remove_listener=lambda *a: None, is_closed=lambda: True)
    made.page, made.active, made._tabs = page, True, [page]
    return made, {"page": page, "frame": page.main_frame}


def test_texts_of_a_run_become_one_row():
    made, source = recorder({"value": "Значение", "time": "Время", "profile": "Профиль"})
    made.receive(source, {"save": "text", "selector": "#price", "sample": "34 EUR"})
    made.receive(source, {"save": "wait", "selector": "#done", "sample": ""})
    made.receive(source, {"save": "text", "selector": ".stock", "sample": "{{name}}"})
    asyncio.run(made.stop())
    steps = made.steps[1:]
    assert [step["action"] for step in steps] == ["extract_text", "wait_element", "extract_text", "write_file"]
    assert steps[0]["field_label"] == "34 EUR" and "field_label" not in steps[2]
    assert steps[-1]["cells"] == {"Время": "{{timestamp}}", "Профиль": "{{name}}", "Price": "{{saved_1}}", "Значение 2": "{{saved_2}}"}
    assert len({step["tag"] for step in steps}) == 4
    asyncio.run(made.stop())
    assert len(made.steps) == 5  # a second stop adds nothing


def test_every_table_has_a_file_of_its_own_and_needs_no_last_step():
    made, source = recorder()
    for _ in range(2):
        made.receive(source, {"save": "table", "selector": "table"}, frame_selectors=["iframe[id=\"x\"]"])
    asyncio.run(made.stop())
    assert [step.get("filename") for step in made.steps[1:]] == [None, "tables.csv", None, "tables-2.csv"]
    assert made.steps[1]["frame_selector"] == ["iframe[id=\"x\"]"] and made.steps[1]["format"] == "table"


def test_nothing_strange_is_written_down():
    made, source = recorder()
    for payload in ({"save": "cookies", "selector": "a"}, {"save": "text", "selector": "{{x}}"}, {"save": "text", "selector": ""}, {"save": "text", "selector": 5}, {"save": "text", "selector": "a" * 2001}):
        made.receive(source, payload)
    made.receive({"page": object(), "frame": None}, {"save": "text", "selector": "a"})
    made.active = False
    made.receive(source, {"save": "text", "selector": "a"})
    assert made.steps == [{"action": "start", "tag": "Start"}]


def test_the_menu_speaks_the_language_of_the_program():
    words = {"text": "Сохранить \"это\"", "strange": "x"}
    script = with_menu(NAMED_SCRIPT, words)
    assert json.dumps(words["text"]) in script and "strange" not in script and WORDS["wait"] in script
    for kind in (QuestionRecorder, WaitingRecorder):
        made = kind()
        made.speak(words)
        assert script in made.PAGE_SCRIPT and MENU_SCRIPT in kind.PAGE_SCRIPT


def test_a_text_with_a_separator_stays_in_its_cell(tmp_path, monkeypatch):
    from app.services.steps import data
    monkeypatch.setattr(data, "OUTPUTS_DIR", tmp_path)
    values = {"{{a}}": "1 299;50\nzl", "{{b}}": "=HYPERLINK(1)", "answers.csv": "answers.csv"}
    run = SimpleNamespace(_apply_template=lambda text: values.get(text, text), _output_directory=tmp_path)
    handler = next(kind for kind in vars(data).values() if isinstance(kind, type) and hasattr(kind, "_action_write_file"))
    step = {"action": "write_file", "filename": "answers.csv", "columns": "A;B", "value": "{{a}};{{b}}", "cells": {"A": "{{a}}", "B": "{{b}}"}}
    for _ in range(2):
        assert asyncio.run(handler._action_write_file(run, step)).status == "next"
    rows = list(csv.reader(io.StringIO((tmp_path / "answers.csv").read_text(encoding="utf-8")), delimiter=";"))
    assert rows == [["A", "B"], ["1 299;50\nzl", "'=HYPERLINK(1)"], ["1 299;50\nzl", "'=HYPERLINK(1)"]]


def test_the_list_of_actions_tells_what_is_saved():
    assert RecorderBridge._detail({"action": "write_file", "filename": "answers.csv"}) == {"own": False, "detail": "answers.csv"}
    assert RecorderBridge._detail({"action": "extract_text", "format": "table", "selector": "table"}) == {"own": True, "detail": "The whole table"}
    assert RecorderBridge._detail({"action": "extract_text", "selector": "#p", "field_label": "34 EUR"}) == {"own": False, "detail": "34 EUR"}


def test_a_price_is_recognised_and_names_never_collide():
    saved = Saved({"price": "Цена"})
    for sample in ("€34.00", "1 299,50 zł", "In stock", "12 pieces", "120 EUR", "Room 34"):
        saved.steps("text", "#a", sample, None)
    assert saved.names == ["Цена", "Цена 2", "Value 3", "Value 4", "Цена 3", "Value 6"]


def recorded():
    saved = Saved()
    steps = [step for sample in ("€34.00", "In stock") for step in saved.steps("text", "#a", sample, None)]
    return [{"action": "start"}, *steps, saved.last_step()]


def test_columns_get_the_names_of_the_person():
    steps = recorded()
    assert columns_of(steps) == [{"name": "Price", "sample": "€34.00"}, {"name": "Value 2", "sample": "In stock"}]
    named = with_names(steps, ["  Lamp; new\n", "Time"])
    assert list(named[-1]["cells"]) == ["Time", "Profile", "Lamp new", "Time 2"]
    assert named[-1]["columns"] == "Time;Profile;Lamp new;Time 2" and named[-1]["cells"]["Lamp new"] == "{{saved_1}}"
    assert steps[-1]["columns"] == "Time;Profile;Price;Value 2"  # what was recorded is not changed in place


@pytest.mark.parametrize("names", [["", " "], ["only one"], []])
def test_strange_names_change_nothing(names):
    assert with_names(recorded(), names) == recorded()


def test_without_saved_texts_there_is_nothing_to_name():
    steps = [{"action": "start"}, {"action": "write_file", "filename": "tables.csv", "value": "{{table_1}}"}]
    assert columns_of(steps) == [] and with_names(steps, []) is steps
