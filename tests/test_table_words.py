"""Excel and the clipboard get the words that the window shows; the file keeps its own."""
from types import SimpleNamespace

from app.services import table_view

WORDS = SimpleNamespace(shown=lambda text, _: {"Price": "Цена", "Sign-in": "Вход"}.get(text, text), cell=lambda column, text, _: "Вход жив" if (column, text) == ("Sign-in", "IN") else text)


def test_words_go_along_and_the_file_stays(tmp_path):
    place = tmp_path / "a.csv"
    place.write_text("Price;Sign-in\n5;IN\nIN;OUT\n", encoding="utf-8")
    before = place.read_bytes()
    assert table_view.as_text(place, WORDS) == "Цена\tВход\n5\tВход жив\nIN\tOUT"
    assert table_view.as_text(place) == "Price\tSign-in\n5\tIN\nIN\tOUT"
    assert place.read_bytes() == before


def test_a_row_longer_than_the_head():
    table = {"name": "a.csv", "head": ["Price"], "rows": [["5", "more"]]}
    assert table_view.in_words(table, WORDS)["rows"] == [["5", "more"]] and table["head"] == ["Price"]
