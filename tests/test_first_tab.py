"""The empty first tab names the profile."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core import first_tab
from app.core.browser_interface import BrowserInterface
from app.ui.first_tab_words import WORDS


def test_names_are_text_and_never_markup():
    page = first_tab.body('<img src=x onerror=1> & "Лавка"', "Glint", True, "203.0.113.5", WORDS)
    assert "<img" not in page and "&lt;img" in page and "Лавка" in page and "203.0.113.5" in page and WORDS["on"] in page
    assert "http" not in page and "src=" not in page.replace("&lt;img src=x", "")


def test_without_a_proxy_it_is_said():
    page = first_tab.body("A", "Glint", False, "", WORDS)
    assert WORDS["off"] in page and WORDS["address"] not in page


@pytest.mark.parametrize("person, words, tabs, url, shown", [(True, WORDS, 0, "about:blank", True), (False, WORDS, 0, "about:blank", False), (True, {}, 0, "about:blank", False),
                                                            (True, WORDS, 2, "about:blank", False), (True, WORDS, 0, "https://a.test/", False)])
def test_only_an_empty_tab_of_a_person_is_filled(person, words, tabs, url, shown):
    page = SimpleNamespace(url=url, evaluate=AsyncMock())
    browser = SimpleNamespace(person_present=person, greeting=words, _session_keeper=SimpleNamespace(opened_tabs=tabs), page=page, profile_name="A", browser_engine="native",
                              _proxy_config=None, _proxy_service=SimpleNamespace(address_seen=lambda: ""), logger=SimpleNamespace(info=lambda *a: None))
    asyncio.run(BrowserInterface._greet(browser))
    assert page.evaluate.called is shown


def test_trouble_does_not_stop_the_browser():
    page = SimpleNamespace(url="about:blank", evaluate=AsyncMock(side_effect=RuntimeError("gone")))
    browser = SimpleNamespace(person_present=True, greeting=WORDS, _session_keeper=None, page=page, profile_name="A", browser_engine="camoufox",
                              _proxy_config=None, _proxy_service=SimpleNamespace(address_seen=lambda: None), logger=SimpleNamespace(info=lambda *a: None))
    asyncio.run(BrowserInterface._greet(browser))
