"""Every usual way to write a proxy is read in the same way everywhere; words are not proxies."""
import pytest

from app.core.proxy_utils import parse_proxy
from app.services.proxy_text import proxy_fields, proxy_line

SAME = ["192.0.2.5:8000:user:pass", "user:pass@192.0.2.5:8000", "user:pass:192.0.2.5:8000", "192.0.2.5;8000;user;pass", "192.0.2.5 8000 user pass", "192.0.2.5:8000 user:pass", "user;pass;192.0.2.5;8000", "192.0.2.5,8000,user,pass"]


def seen(text):
    details = parse_proxy(text)[1]
    return details and (details.scheme, details.host, details.port, details.username or "", details.password or "")


@pytest.mark.parametrize("line", SAME)
def test_one_proxy_however_it_is_written(line):
    assert seen(proxy_line(line)) == ("socks5", "192.0.2.5", 8000, "user", "pass") and "://" not in proxy_line(line)


@pytest.mark.parametrize("line,wanted", [
    ("http://user:pass@192.0.2.5:8000", ("http", "192.0.2.5", 8000, "user", "pass")), ("http 192.0.2.5 8000 user pass", ("http", "192.0.2.5", 8000, "user", "pass")),
    ("socks5://user:pass:192.0.2.5:1080", ("socks5", "192.0.2.5", 1080, "user", "pass")), ("192.0.2.5:8000", ("socks5", "192.0.2.5", 8000, "", "")), ("proxy:8080", ("socks5", "proxy", 8080, "", "")),
    ("user:1234:gate.example.com:8000", ("socks5", "gate.example.com", 8000, "user", "1234")), ("gate.example.com:8000:user:1234", ("socks5", "gate.example.com", 8000, "user", "1234")),
    ("192.0.2.5:8000:user:p@ss:w/rd%", ("socks5", "192.0.2.5", 8000, "user", "p@ss:w/rd%")), ("[2001:db8::1]:8000:user:pass", ("socks5", "2001:db8::1", 8000, "user", "pass")),
    ("192.0.2.5:8000:user-country-de;session=1:pass", ("socks5", "192.0.2.5", 8000, "user-country-de;session=1", "pass")), ("user;c=de:pass@192.0.2.5:8000", ("socks5", "192.0.2.5", 8000, "user;c=de", "pass"))])
def test_other_forms(line, wanted):
    assert seen(proxy_line(line)) == wanted
    assert tuple(proxy_fields(line).values()) == wanted


@pytest.mark.parametrize("line", ["", "hello", "not a proxy 69", "call me at 8000", "192.0.2.5", "192.0.2.5:99999", "ftp://192.0.2.5:21", "Прокси купить тут", "user:pass", "my proxies: 5"])
def test_words_are_not_a_proxy(line):
    assert proxy_line(line) == "" and proxy_fields(line) == {}


def test_a_line_kept_from_before_works_in_the_browser_too():
    assert seen("user:pass:192.0.2.5:8000") == ("socks5", "192.0.2.5", 8000, "user", "pass")
    assert parse_proxy("not a proxy 69") == (None, None)


def test_the_settings_of_one_proxy():
    from app.ui.bridge.proxies import ProxiesBridge

    def read(value, before):
        return ProxiesBridge.readProxy(None, value, before)
    assert read("user:pass:192.0.2.5:8000", "x") == "192.0.2.5:8000:user:pass"
    assert read("some words", "192.0.2.5:8000") == "" and read("", "") == ""
    assert read(" old words ", "old words") == "old words"  # only the name is changed


@pytest.mark.parametrize("line, reason", [
    ("vless://b831381d@nl.example.com:443?security=reality#NL", "VPN"), ("ss://YWVz@192.0.2.5:8388#NL", "VPN"), ("vmess://eyJhZGQiOiIx", "VPN"), ("Trojan://pass@192.0.2.5:443", "VPN"),
    ("tg://proxy?server=192.0.2.5&port=443&secret=ee12", "TELEGRAM"), ("https://t.me/proxy?server=192.0.2.5&port=443&secret=ee12", "TELEGRAM"),
    ("https://vpn.example.com/sub/abc", "LINK"), ("192.0.2.5", "PORT"), ("proxy.example.com", "PORT"), ("192.0.2.400:8000", "NUMBERS"), ("192.0.2.5:99999", "NUMBERS"), ("мой прокси", "FORM"), ("192.0.2.5:8000:user:pass[https://x.example/ip]", "FORM")])
def test_what_is_not_a_proxy_is_named(line, reason):
    from app.services import proxy_text

    assert proxy_line(line) == "" and proxy_text.why_not(f"192.0.2.9:8000\n{line}") == getattr(proxy_text, reason)


def test_a_socks_link_of_telegram_is_an_ordinary_proxy():
    from app.services import proxy_text

    assert proxy_line("https://t.me/socks?server=192.0.2.5&port=1080&user=a&pass=b%3Ac") == "socks5://a:b%3Ac@192.0.2.5:1080"
    assert proxy_line("tg://socks?server=proxy.example.com&port=1080") == "socks5://proxy.example.com:1080" and proxy_text.why_not("192.0.2.5:8000") == ""
