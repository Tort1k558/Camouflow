"""Ready scenarios are found by the Russian words that a person sees."""
import pytest

from app.services.market_search import matching, translated_query

ROWS = [{"title": "Watch a price", "description": "", "category": "E-commerce", "tags": ["price"]},
        {"title": "Save a table from a page", "description": "", "category": "Scraping", "tags": []},
        {"title": "Мой сценарий", "description": "Всё своё", "category": "Utility", "tags": None}, None]


@pytest.mark.parametrize("query, found", [("цен", ["Watch a price"]), ("цена", ["Watch a price"]), ("таблица", ["Save a table from a page"]), ("ТАБЛИЦУ страницы", ["Save a table from a page"]), ("все", ["Мой сценарий"]), ("table страницы", ["Save a table from a page"]), ("нет такого", [])])
def test_translated_and_own_texts_are_searched(query, found):
    assert [row["title"] for row in matching(ROWS, query)] == found


def test_english_queries_stay_with_the_server():
    assert not translated_query("price") and translated_query("цена")
