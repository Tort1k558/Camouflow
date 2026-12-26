"""The interface in other languages: complete, switchable, and English is never changed by it."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from app.ui.language import LANGUAGES, Catalog, counted, load_catalog

ROOT = Path(__file__).resolve().parents[1]


def texts():
    return json.loads((ROOT / "app/qml/i18n/ru.json").read_text(encoding="utf-8"))


def test_every_visible_text_is_marked_and_translated():
    result = subprocess.run([sys.executable, "-X", "utf8", "scripts/mark_texts.py", "--check"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr


def test_translations_keep_values_spaces_and_line_breaks():
    for source, text in texts().items():
        assert text.strip() or not source.strip(), source
        assert re.match(r"\s*", source)[0] == re.match(r"\s*", text)[0] and re.search(r"\s*\Z", source)[0] == re.search(r"\s*\Z", text)[0], source
        assert source.count("{}") == text.count("{}") and source.count("%1") == text.count("%1"), source


def test_messages_with_values():
    catalog = Catalog({"Deleted {} profiles": "Удалено профилей: {}", "Cannot open {}: {}": "Не удалось открыть {}: {}", "The proxy does not answer": "Прокси не отвечает", "{} {}": "нет", "Same": "Same"})
    assert catalog.message("Deleted 5 profiles") == "Удалено профилей: 5"
    assert catalog.message("Cannot open Shop {}: The proxy does not answer") == "Не удалось открыть Shop {}: Прокси не отвечает"
    for unknown in ("Something else", "Same", "Deleted 5 profiles now", ""):
        assert catalog.message(unknown) == unknown


def test_a_missing_or_broken_catalog_means_english(tmp_path):
    assert load_catalog("en", tmp_path) is None and load_catalog("ru", tmp_path) is None and load_catalog("../x", tmp_path) is None
    (tmp_path / "ru.json").write_text("[1", encoding="utf-8")
    assert load_catalog("ru", tmp_path) is None


@pytest.mark.parametrize("language", [code for code in LANGUAGES if code != "en"])
def test_the_catalog_is_shipped(language):
    assert load_catalog(language, ROOT / "app/qml/i18n").exact
    assert 'ROOT / "app" / "qml"' in (ROOT / "camouflow.spec").read_text(encoding="utf-8")  # the package takes the whole folder


def test_numbers_get_the_right_form():
    assert [counted(n, "profile", "ru") for n in (0, 1, 3, 5, 11, 12, 21, 22, 111)] == [
        "0 профилей", "1 профиль", "3 профиля", "5 профилей", "11 профилей", "12 профилей", "21 профиль", "22 профиля", "111 профилей"]
    assert [counted(n, "row", "en") for n in (0, 1, 2)] == ["0 rows", "1 row", "2 rows"]


def test_ready_scenarios_are_translated_and_own_names_are_not():
    from types import SimpleNamespace

    from app.ui.language import LanguageBridge
    fake = SimpleNamespace(_catalog=load_catalog("ru", ROOT / "app/qml/i18n"))
    assert LanguageBridge.scenario(fake, "Watch a price", "ru") == "Следить за ценой"
    assert LanguageBridge.scenario(fake, "Profiles", "ru") == "Profiles" and LanguageBridge.scenario(fake, None, "ru") == ""


def test_run_details_keep_names_and_output():
    from app.ui.language import translated_details
    words = load_catalog("ru", ROOT / "app/qml/i18n")
    text = "Scenario:  Profile\nProfile:   Queued\nResult:    Failed\nError:     a: b\nFiles:     C:\\x\n\nPython output:\nError: mine\n\nResult: mine"
    lines = translated_details(text, words).split("\n")
    assert [line.split() for line in lines[:3]] == [["Сценарий:", "Profile"], ["Профиль:", "Queued"], ["Результат:", "Ошибка"]]
    assert lines[3].endswith("a: b") and lines[4].endswith("C:\\x") and lines[6:] == ["Вывод Python:", "Error: mine", "", "Result: mine"]
    assert translated_details("Error:     Element not found for click", words) == "Ошибка: Не найден элемент, на который нужно нажать"


def test_several_messages_in_one_text_are_translated_one_by_one():
    from types import SimpleNamespace

    from app.ui import language
    owner = next(value for value in vars(language).values() if isinstance(value, type) and "lines" in vars(value))
    words = {"Opened": "Открыт", "Closed": "Закрыт"}
    screen = SimpleNamespace(shown=lambda text, _: words.get(text, text))
    assert owner.lines(screen, "Opened\nmy own note\nClosed", "ru") == "Открыт\nmy own note\nЗакрыт" and owner.lines(screen, None, "ru") == ""


def test_the_warning_of_a_task_is_translated():
    from types import SimpleNamespace

    from app.ui.bridge.tasks import TasksBridge
    review = TasksBridge.review.fget(SimpleNamespace(_steps=[]))
    assert load_catalog("ru", ROOT / "app/qml/i18n").exact[review]
