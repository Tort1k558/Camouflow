"""What stands first in the market while there are hardly any downloads."""
from app.services.market_search import ENOUGH, FIRST, useful_first


def row(title, downloads=0):
    return {"title": title, "downloads": downloads}


def test_the_most_useful_first_while_downloads_say_nothing():
    rows = [row("Check that a site works", 2), row("Something new"), row(FIRST[1]), row(FIRST[0])]
    assert [item["title"] for item in useful_first(rows)] == [FIRST[0], FIRST[1], "Check that a site works", "Something new"]
    assert useful_first([]) == []


def test_real_popularity_is_left_alone():
    rows = [row("Something new", ENOUGH), row(FIRST[0], None)]
    assert useful_first(rows) == rows
