"""The page of the log tells what has happened, not what a similar sentence would mean."""
import ast
import re
from pathlib import Path

import pytest

from app.ui.explain_error import explain
from app.ui.language import load_catalog

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog("ru", ROOT / "app/qml/i18n")


def said(text):
    return CATALOG.message(explain(text))


@pytest.mark.parametrize("line, russian", [
    ("Scenario Save a table from a page stopped at step 3: Selector table >> nth=0 not found (artifacts: C:\\\\x)",
     "Сценарий «Сохранить таблицу со страницы» остановился на шаге 3: На этой странице нет таблицы"),
    ("Scenario Моя: цены stopped at step 2: Element not found for click", "Сценарий «Моя: цены» остановился на шаге 2: На странице нет кнопки"),
    ("Task Watch a price failed in profile Анна", "Задача «Следить за ценой» не выполнена, профиль: Анна"), ("Scenario X not found", "Сценарий «X» не найден")])
def test_lines_of_a_run(line, russian):
    assert said(line).startswith(russian)


def _messages():
    for path in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("info", "warning", "error", "exception")
                    and "logger" in ast.unparse(node.func.value).lower() and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                yield node.args[0].value


def test_no_line_of_the_log_is_taken_for_another_one():
    wrong = []
    for message in set(_messages()):
        parts = re.split(r"%(?:\.\d+)?[sdrf]", message)
        if len(parts) < 2 or not "".join(parts).strip(" :"):
            continue
        for last in ("ABC", "Selector #x not found"):
            text = "7".join(parts[:-1]) + last + parts[-1]
            shown = said(text)
            fixed = [word for part in parts for word in re.findall(r"[A-Za-z]{4,}", part)]
            if shown != explain(text) and sum(word in shown for word in fixed) > max(1, len(fixed) // 2):
                wrong.append((text, shown))  # half of the sentence was taken for a name
    assert not wrong


def test_what_a_browser_does_inside_stays_in_the_file():
    from types import SimpleNamespace

    from app.ui.bridge.logs import LogsBridge

    shown = []
    rows = [{"level": level, "message": message} for level, message in (
        ("INFO", "Starting browser for A"), ("INFO", "native context started for A"), ("INFO", "Timezone detected via geo lookup -> Europe/Helsinki"),
        ("WARNING", "Browser closed detected for A"), ("ERROR", "Closing native resources for A"))]
    bridge = SimpleNamespace(_rows=rows, _level_filter="all", _model=SimpleNamespace(set_rows=shown.extend))
    LogsBridge._apply(bridge)
    assert [row["level"] for row in shown] == ["ERROR", "WARNING", "INFO"] and bridge._counts == {"all": 3, "errors": 1, "warnings": 2}
    assert len(rows) == 5
