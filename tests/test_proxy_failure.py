"""A person learns why the proxy does not work, and one launch asks for the country once."""
import logging
from types import SimpleNamespace

import pytest

from app.core.browser_proxy_service import BrowserProxyService
from app.core.proxy_failure import reason

LOG = logging.getLogger("test")


def service(monkeypatch, *answers, reachable=True):
    proxy = BrowserProxyService("P", {"server": "x"}, SimpleNamespace(scheme="socks5", host="h", port=1), LOG, LOG)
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


@pytest.mark.parametrize("error, expected", [("timed out", [10, 4]), ("certificate has expired", [10, 10, 10]), ("SOCKS5 authentication failed", [10])])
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
    proxy = BrowserProxyService("P", {"server": "x"}, SimpleNamespace(scheme="socks5", host="h", port=1), LOG, LOG)
    monkeypatch.setattr(proxy, "geo_proxy_context", through)
    assert proxy.fetch_country()["error"] == error and waits == expected


def answers(monkeypatch, *payloads):
    import io
    import json
    from contextlib import contextmanager
    asked, payloads = [], list(payloads)

    class Opener:
        def open(self, url, timeout):
            asked.append(url)
            return io.BytesIO(json.dumps(payloads.pop(0)).encode())

    @contextmanager
    def through():
        yield Opener()
    proxy = BrowserProxyService("P", {"server": "x"}, SimpleNamespace(scheme="socks5", host="h", port=1), LOG, LOG)
    monkeypatch.setattr(proxy, "geo_proxy_context", through)
    return proxy, asked


LIMIT = {"success": False, "message": "You've hit the monthly limit"}


def test_a_polite_refusal_is_not_an_answer(monkeypatch):
    proxy, asked = answers(monkeypatch, LIMIT, {"status": "success", "countryCode": "PL", "timezone": "Europe/Warsaw"})
    assert proxy.detect_locale() == "pl-PL" and proxy.detect_timezone() == "Europe/Warsaw" and len(asked) == 2
    proxy, asked = answers(monkeypatch, LIMIT, {"status": "fail", "message": "quota"}, {"ip": "1.1.1.1", "country": "DE", "timezone": "Europe/Berlin"})
    assert proxy.detect_locale() == "de-DE" and proxy.detect_timezone() == "Europe/Berlin" and len(asked) == 3
    proxy, asked = answers(monkeypatch, LIMIT, {"status": "fail"}, {"error": {"title": "Rate limit"}})
    assert proxy.fetch_country()["success"] is False and len(asked) == 3


@pytest.mark.parametrize("results, asked, ok", [
    ([(True, 5, "", {"http_status": 200, "ip": "a"})], 1, True),
    ([(False, 5, "limit", {"http_status": 200}), (True, 7, "", {"http_status": 200, "ip": "b"})], 2, True),
    ([(False, 5, "http status 429", {"http_status": 429}), (False, 5, "x", {"http_status": 403}), (False, 5, "y", {"http_status": 500})], 3, False),
    ([(False, 5, "http status 407", {"http_status": 407})], 1, False), ([(False, 5, "timed out", {})], 1, False)])
def test_a_working_proxy_is_not_blamed_for_the_limit_of_a_service(monkeypatch, results, asked, ok):
    from app.services import proxy_health
    urls, left = [], list(results)
    monkeypatch.setattr(proxy_health, "_probe", lambda value, timeout, url: (urls.append(url), left.pop(0))[1])
    found = proxy_health.probe_proxy_endpoint("socks5://h:1")
    assert found[0] is ok and len(set(urls)) == asked and (ok or found[2] == results[0][2])
