"""Short answers of the ready scenarios are shown in words, and nothing else is touched."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from app.ui.answers import BY_COLUMN, BY_SCENARIO, cell_in_words, in_words

ROOT = Path(__file__).parents[1]
SIGNED = "See which profiles are still signed in"


@pytest.mark.parametrize("scenario, text, wanted", [
    (SIGNED, "OUT · https://a.test/", "Sign in again · https://a.test/"), (SIGNED, "Shop: IN · https://a.test/", "Shop: Signed in · https://a.test/"),
    (SIGNED, "PAGE DID NOT OPEN", "The page did not open"), (SIGNED, "OUTLET · x", "OUTLET · x"), ("Find a phrase on a page", "MISSING · FOUND · x", "Not on the page · FOUND · x"),
    ("My countries", "IN · 34", "IN · 34"), (SIGNED, "", "")])
def test_words(scenario, text, wanted):
    assert in_words(scenario, text) == wanted


def test_cells():
    assert cell_in_words("Sign-in", "OUT") == "Sign in again" and cell_in_words("Country", "IN") == "IN" and cell_in_words("State", "OK") == "OK" and cell_in_words("Sign-in", "INSIDE") == "INSIDE"


def test_the_market_writes_what_is_known_and_every_word_is_translated():
    spec = importlib.util.spec_from_file_location("market_build", ROOT / "market/build.py")
    market = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(market)
    written = {}
    for row in market.scenarios():
        for step in row["definition"]["steps"]:
            if step["action"] == "write_file":
                written.setdefault(row["title"], set()).update(part for part in step["value"].split(";") if re.fullmatch(r"[A-Z][A-Z ]+", part))
    assert {title: words for title, words in written.items() if words} == {title: set(words) for title, words in BY_SCENARIO.items()}
    russian = json.loads((ROOT / "app/qml/i18n/ru.json").read_text(encoding="utf-8"))
    assert all("answer:" + word in russian for words in [*BY_SCENARIO.values(), *BY_COLUMN.values()] for word in words.values())
