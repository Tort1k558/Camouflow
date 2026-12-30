"""What the AI did becomes a task like a recorded one."""
import pytest

from app.services.task_inputs import address_input, input_fields, one_window, prepare_ai

STEPS = [{"action": "goto", "value": "https://shop.test/lamp"}, {"action": "extract_text", "selector": ".price", "to_var": "price"}, {"action": "extract_text", "selector": "table", "to_var": "rows"}]


def test_the_page_can_be_changed_and_is_filled_in_for_the_first_run():
    steps = prepare_ai(STEPS[:2], {}, {"price": "34 EUR"}, {"time": "Время", "profile": "Профиль", "page": "Адрес страницы"})
    assert steps[0]["_task"] and address_input(steps) == "page_url" and steps[1]["value"] == "{{page_url}}"
    assert input_fields(steps) == [{"name": "page_url", "label": "Адрес страницы", "value": "https://shop.test/lamp"}]
    written = [step for step in steps if step["action"] == "write_file"]
    assert [step["filename"] for step in written] == ["answers.csv"]
    assert written[0]["cells"] == {"Время": "{{timestamp}}", "Профиль": "{{name}}", "Price": "{{price}}", "URL": "{{page_url}}"}
    assert one_window({"launch_item": "u", "policy": "unchanged", "steps": steps})


def test_tables_become_tables():
    steps = prepare_ai(STEPS, {}, {"rows": [{"Name": "A"}], "price": "1"})
    assert [step["filename"] for step in steps if step["action"] == "write_file"] == ["answers.csv", "rows.csv"]
    assert steps[-1]["value"] == "{{rows}}"


def test_an_input_named_by_hand_stays():
    steps = prepare_ai(STEPS[:2], {"lamp": "https://shop.test/lamp"}, {"price": "1"})
    assert address_input(steps) == "lamp" and [field["name"] for field in input_fields(steps)] == ["lamp"]


@pytest.mark.parametrize("steps", [[], [{"action": "goto", "value": "about:blank"}], [{"action": "click", "selector": "#a"}]])
def test_a_task_without_a_page_or_answers_is_still_a_task(steps):
    made = prepare_ai(steps, {}, {})
    assert made[0]["_task"] and input_fields(made) == [] and not any(step["action"] == "write_file" for step in made)


def test_an_answer_may_have_the_name_of_the_page():
    steps = prepare_ai([STEPS[0], {**STEPS[1], "to_var": "page_url"}], {}, {"page_url": "x"})
    assert address_input(steps) == "start_page_url"


@pytest.mark.parametrize(("task", "name"), [
    ("Цена лампы на https://shop.test/lamp.", "Цена лампы на"),
    ("Скажи, сколько сейчас стоит этот товар и есть ли он в наличии.", "Скажи, сколько сейчас стоит этот товар"),
    ("Collect all products of the catalog with every one of their properties", "Collect all products of the catalog with every one of their"),
    ("a" * 90, "a" * 60), ("", ""),
])
def test_the_name_of_a_task_does_not_end_in_the_middle_of_a_thought(task, name):
    from app.ui.bridge.ai import task_name
    assert task_name(task) == name


def test_a_person_reads_the_answer_and_not_the_status():
    from app.ui.bridge.ai import answer_text
    assert answer_text("success: Товар стоит 34 евро: он в наличии.") == "Товар стоит 34 евро: он в наличии."
    assert answer_text("success: Two goods.\n\n| Name | Price |\n|---|---|\n| Lamp | 34 |") == "Two goods."
    assert answer_text("") == "" and answer_text("success: ") == ""
