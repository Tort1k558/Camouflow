"""The table of Dolphin Anty, by the template from their help."""
import json

import pytest

from app.services import dolphin_file, move_in
from app.ui.bridge.profiles import ProfilesBridge

HEAD = ["Profile name", "Cookie", "Proxy type", "Proxy", "User Agent", "Notes", "", ""]
COOKIE = json.dumps([{"domain": ".shop.test", "expirationDate": 4102444800000, "httpOnly": True, "name": "sid", "path": "/", "secure": True, "value": 'a"b'}])


def read(monkeypatch, tmp_path, *lines):
    monkeypatch.setattr(move_in.sheet_file, "rows", lambda path: [HEAD, *lines])
    (tmp_path / "list.xlsx").write_bytes(b"x")
    return move_in.read([tmp_path / "list.xlsx"], ProfilesBridge._cookie_draft, [], lambda value: bool(ProfilesBridge._parse_proxy_value(value)))


def test_the_template_with_its_doubled_quotation_marks(monkeypatch, tmp_path):
    plain = json.dumps([{"domain": ".shop.test", "name": "sid", "path": "/", "value": "1"}])
    rows = read(monkeypatch, tmp_path, ["Example. Available formats", "json\\netscape", "http/https/socks5/ssh", "192.168.0.1:8000:login:password", "", ""], ["Facebook account 1 (example)", "[]", "", "", "", ""],
                ["Shop 1", plain.replace('"', '""'), "socks5", "info:ff8@203.0.113.5:1080", "Mozilla/5.0", "my shop\nEmail password: secret"], ["Shop 2", COOKIE, "http", "203.0.113.6:8000:me:p:w", "", ""],
                ["Shop 3", ".shop.test\tTRUE\t/\tTRUE\t0\tsid\t1", "", "", "", ""], ["", "", "", "", "", ""])
    assert [(row["name"], row["problem"], len(row["cookies"]), row["proxy"]) for row in rows] == [
        ("Shop 1", "", 1, "socks5://info:ff8@203.0.113.5:1080"), ("Shop 2", "", 1, "http://me:p%3Aw@203.0.113.6:8000"), ("Shop 3", "", 1, "")]
    assert rows[0]["note"] == "my shop" and rows[1]["cookies"][0]["value"] == 'a"b'


@pytest.mark.parametrize(("kind", "value"), [("ssh", "203.0.113.5:22:a:b"), ("", "203.0.113.5:1080"), ("http", "nonsense")])
def test_a_proxy_that_cannot_be_moved_is_told_and_not_lost(monkeypatch, tmp_path, kind, value):
    assert read(monkeypatch, tmp_path, ["Shop", "", kind, value, "", ""])[0]["problem"] == dolphin_file.PROXY


@pytest.mark.parametrize(("name", "data", "told"), [
    ("Shop 1.json", {"https://web.shop.test": {"token": "x"}}, True), ("Shop 2.json", [{"origin": "https://shop.test", "localStorage": []}], True), ("localstorage-3.json", {"token": "x"}, True),
    ("localstorage-4.json", json.loads(COOKIE), False), ("Shop 5.json", {"cookies": json.loads(COOKIE), "origins": []}, False)])
def test_local_storage_is_named_and_cookies_are_not_mistaken_for_it(tmp_path, name, data, told):
    (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")
    row = move_in.read([tmp_path / name], ProfilesBridge._cookie_draft, [])[0]
    assert row["problem"].startswith("This is local storage") is told and bool(row["cookies"]) is not told


def test_a_cookie_without_a_date_is_kept_until_the_browser_is_closed(monkeypatch, tmp_path):
    cookies = [{"domain": ".shop.test", "expirationDate": 0, "name": "login", "path": "/", "value": "1"}, {"domain": ".shop.test", "expirationDate": 1692469520560, "name": "old", "path": "/", "value": "1"}]
    row = read(monkeypatch, tmp_path, ["Shop", json.dumps(cookies), "", "", "", ""])[0]
    assert [(cookie["name"], cookie["expires"]) for cookie in row["cookies"]] == [("login", -1)]
