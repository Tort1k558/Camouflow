"""Nobody with the packaged program is asked to run pip, and the market gets a category it knows."""
import re
import sys
from pathlib import Path

from app.ui.bridge.scenarios import MARKET_CATEGORIES
from app.utils import missing_files

APP = Path(missing_files.__file__).parents[1]


def test_the_command_is_only_for_developers(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert missing_files.advice("Run: pip install x") == missing_files.AGAIN
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert missing_files.advice("Run: pip install x") == "Run: pip install x"


def test_every_message_with_pip_goes_through_the_advice():
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8-sig")
        for found in re.finditer(r'raise \w+\((?!advice)[^)]*pip install', text):
            raise AssertionError(f"{path.name}: {found[0][:80]}")


def test_the_list_of_categories_is_the_one_of_the_market():
    page = (APP / "qml/pages/ScenariosPage.qml").read_text(encoding="utf-8")
    model = re.search(r'id: publishCategory;.*?model: \[([^\]]+)\]', page)[1]
    assert re.findall(r'"([^"]+)"', model) == MARKET_CATEGORIES[1:]
