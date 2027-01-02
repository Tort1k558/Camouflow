"""Errors of real browsers turn into words that tell what to do."""
import json
from pathlib import Path

import pytest

from app.ui.explain_error import explain
from app.ui.language import load_catalog

ROOT = Path(__file__).resolve().parents[1]
REAL = json.loads((ROOT / "tests/real_browser_errors.json").read_text(encoding="utf-8"))
EXPECTED = {"host": "The page did not open in 2.5 seconds: no-such-site-cf.test", "refused": "The site does not answer: 127.0.0.1", "slow": "The page did not open in 2.5 seconds: 127.0.0.1", "drop": "The site does not answer: 127.0.0.1",
            "cert": "The secure connection to the site failed: 127.0.0.1", "missing": "The element was not found in 1.2 seconds: #none", "covered": "Something on the page covers the element: #go", "hidden": "The element is on the page but not visible: #hid",
            "disabled": "The site keeps the element disabled: #off", "strict": "3 elements fit, choose a more exact one: a", "wait": "The element was not found in 1.2 seconds: #none", "load": "The page did not change in 1.2 seconds",
            "closed": "The browser was closed before the work was finished", "proxy dead": "The proxy does not answer", "socks dead": "The proxy does not answer", "proxy login": "Check"}


@pytest.mark.parametrize("name", REAL)
def test_real_errors(name):
    words = explain(REAL[name])
    assert EXPECTED[name.split(" ", 1)[1]] in words and "\n" not in words and "ERR" not in words
    shown = load_catalog("ru", ROOT / "app/qml/i18n").message(words)
    assert shown != words and not {"the", "page", "element", "proxy"} & set(shown.lower().split())
    assert explain(f"timeout: {REAL[name]} (artifacts: C:/outputs/runs/a)") == words
    assert explain("Step 3: " + REAL[name]) == "Step 3: " + words


@pytest.mark.parametrize("text", ["", "Profile not found", "timeout", "The price is 5", "Browser closed: Shop"])
def test_other_messages_stay(text):
    assert explain(text) == text


def test_errors_that_were_not_collected():
    assert explain("Page.goto: net::ERR_NAME_NOT_RESOLVED at https://shop.test/a?b=1") == "The site was not found: shop.test"
    assert explain("Page.goto: net::ERR_BLOCKED_BY_CLIENT at http://shop.test/").startswith("The browser did not open the site: it has no HTTPS") and explain("Page.goto: net::ERR_BLOCKED_BY_CLIENT at http://shop.test/").endswith("shop.test")
    assert explain("407 Proxy Authentication Required") == "The proxy did not accept the login or password"
    assert explain("Page.click: Timeout 500ms exceeded.") == "The page did not react in 0.5 seconds"


def test_the_folder_and_the_protocol_are_not_shown():
    assert explain("Element not found for click (artifacts: C:\\Users\\me\\outputs\\runs\\a)").startswith("The button or link of this step is not on the page")
    log = "\nCall log:\n  - navigating to \"http://127.0.0.1:9/\"\n (artifacts: C:/a)"
    assert explain("playwright_error: Page.goto: net::ERR_UNSAFE_PORT at http://127.0.0.1:9/" + log) == "The page could not be opened (ERR_UNSAFE_PORT)"
    assert explain("Step 2: playwright_error: Locator.fill: Error: Element is not an <input>" + log) == "Step 2: Error: Element is not an <input>"
    assert explain("timeout: slow (artifacts: C:/a)") == "slow" and explain("A note\nof two lines") == "A note\nof two lines"


@pytest.mark.parametrize("error, russian", [
    ("Selector table >> nth=0 not found", "На этой странице нет таблицы"), ("selector_changed: Selector #price not found", "На странице этого нет: #price"),
    ("Element not found for extract_text", "На странице нет того, что читает этот шаг"), ("Element not found for typing", "На странице нет поля из этого шага"),
    ("Protocol error (Page.navigate): Cannot navigate to invalid URL", "Это не адрес сайта. Напишите его так: example.com")])
def test_a_person_without_code_learns_what_to_do(error, russian):
    catalog = load_catalog("ru", ROOT / "app/qml/i18n")
    assert catalog.message(explain(error)).startswith(russian)
    assert "elector" not in explain(error) and "Protocol" not in explain(error)


@pytest.mark.parametrize("error, russian", [
    ("BrowserType.launch_persistent_context: Target page, context or browser has been closed\nBrowser logs:\n\n<launching> C:\\x\\chrome.exe --a", "Браузер закрылся сразу после запуска"),
    ("Page.goto: net::ERR_PROXY_CONNECTION_FAILED at https://a.test/", "Прокси не отвечает"), ("Invalid timezone ID: UTC+3", "Браузеры не знают часового пояса")])
def test_the_profile_that_did_not_open_is_named(error, russian):
    said = load_catalog("ru", ROOT / "app/qml/i18n").message(explain(f"Cannot start Магазин: 2: {error}"))
    assert "Магазин: 2" in said and russian in said and "launching" not in said


def test_a_reason_of_our_own_stays_whole():
    assert explain("Cannot start Shop: The proxy is empty: add one") == "Cannot start Shop: The proxy is empty: add one"
