import importlib.util
from pathlib import Path

import pytest

from app.services import step_form
from app.services.steps.numbers import read_number
from app.services.task_inputs import input_fields

SCRIPT = Path(__file__).resolve().parents[1] / "market/build.py"
CATEGORIES = {"Social", "Ads", "E-commerce", "Scraping", "Warm-up", "QA", "Utility"}


def published():
    spec = importlib.util.spec_from_file_location("market_build", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.scenarios()


@pytest.mark.parametrize("row", published(), ids=lambda row: row["title"])
def test_published_scenario_is_complete(row):
    steps = row["definition"]["steps"]
    tags = [step["tag"] for step in steps]
    assert len(set(tags)) == len(tags) and steps[0]["action"] == "start" and steps[-1]["action"] == "end"
    assert row["category"] in CATEGORIES and row["description"] and len(row["title"]) < 60
    for step in steps:
        assert step["action"] in step_form.FIELDS and step["action"] != "python"
        assert {step.get("next_success_step", tags[0]), step.get("next_error_step", tags[0])} <= set(tags)
    text = repr(steps[1:])
    for field in input_fields(steps):
        assert "{{" + field["name"] + "}}" in text and field["label"]


@pytest.mark.parametrize("text,number", [
    ("100", 100), ("1.299", 1.299), ("-5", -5), ("€1,299.00", 1299), ("1.299,00 €", 1299), ("1 299,50 zł", 1299.5), ("1\u00a0299\u00a0₽", 1299),
    ("$1,299", 1299), ("1.299 €", 1299), ("1.299.000 đ", 1299000), ("CHF 1'299.50", 1299.5), ("Price: 12,5", 12.5), ("0,125 BTC", 0.125),
    ("\u221215 %", -15), ("$ 7", 7), ("12,345,678", 12345678), ("0", 0),
])
def test_numbers_are_read_as_people_write_them(text, number):
    assert read_number(text) == pytest.approx(number)


@pytest.mark.parametrize("text,problem", [("", "no number"), ("Sold out", "no number"), ("Was €100 now €80", "several numbers"), (None, "no number")])
def test_unclear_text_is_not_guessed(text, problem):
    with pytest.raises(ValueError, match=problem):
        read_number(text)
