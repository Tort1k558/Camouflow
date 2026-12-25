"""A person learns why the proxy does not work, and one launch asks for the country once."""
import logging
from types import SimpleNamespace

import pytest

from app.core.browser_proxy_service import BrowserProxyService
from app.core.proxy_failure import reason

LOG = logging.getLogger("test")


def service(monkeypatch, *answers, reachable=True):
    proxy = BrowserProxyService("P", {"server": "x"}, SimpleNamespace(host="h", port=1), LOG, LOG)
    asked, answers = [], list(answers)
    if reachable:
        monkeypatch.setattr(proxy, "probe_endpoint", lambda: True)
    monkeypatch.setattr(proxy, "_ask_country", lambda timeout=10: (asked.append(1), answers.pop(0))[1])
    return proxy, asked


@pytest.mark.parametrize("text, words", [("Tunnel connection failed: 407 x", "Wrong login"), ("SOCKS5 authentication failed", "Wrong login"), ("[WinError 10061] x", "refused"), ("[WinError 10060] x", "No answer"),
                                         ("timed out", "No answer"), ("[Errno 11001] getaddrinfo failed", "not found"), ("strange", "strange"), ("", "")])
def test_reasons(text, words):
    assert words in reason(text)


def test_the_reason_is_kept_for_the_message(monkeypatch):
    proxy, _ = service(monkeypatch, {"success": False, "error": "SOCKS5 authentication failed"})
    assert not proxy.verify_connection() and proxy.failure == "Wrong login or password"
    proxy, _ = service(monkeypatch, {"success": False, "details": {}})
    assert not proxy.verify_connection() and "country" in proxy.failure


def test_one_launch_asks_once(monkeypatch):
    proxy, asked = service(monkeypatch, {"country_code": "PL", "timezone": {"id": "Europe/Warsaw"}}, {"country_code": "DE"})
    assert proxy.verify_connection() and proxy.detect_locale() == "pl-PL" and proxy.detect_timezone() == "Europe/Warsaw" and len(asked) == 1
    proxy._place = (proxy._place[0] - 61, proxy._place[1])
    assert proxy.fetch_country()["country_code"] == "DE"


def test_a_failure_is_not_remembered(monkeypatch):
    proxy, asked = service(monkeypatch, {"success": False, "error": "timed out"}, {"country_code": "PL"})
    assert not proxy.verify_connection() and proxy.verify_connection() and len(asked) == 2


def test_the_whole_message_in_russian():
    from pathlib import Path

    from app.ui.language import load_catalog
    message = load_catalog("ru", Path(__file__).resolve().parents[1] / "app/qml/i18n").message
    assert message("Cannot start Shop: Proxy verification failed: Wrong login or password") == "Не удалось открыть Shop: Прокси не работает: " + message("Wrong login or password")


@pytest.mark.parametrize("error, expected", [("timed out", [10, 4]), ("certificate has expired", [10, 10])])
def test_a_silent_proxy_is_not_waited_for_twice(monkeypatch, error, expected):
    from contextlib import contextmanager
    waits = []

    class Opener:
        def open(self, url, timeout):
            waits.append(timeout)
            raise OSError(error)

    @contextmanager
    def through():
        yield Opener()
    proxy = BrowserProxyService("P", {"server": "x"}, SimpleNamespace(host="h", port=1), LOG, LOG)
    monkeypatch.setattr(proxy, "geo_proxy_context", through)
    assert proxy.fetch_country()["error"] == error and waits == expected
