"""Moving accounts from another browser by files with cookies."""
import asyncio
import json
import logging
import time

import pytest

from app.core import waiting_cookies
from app.services import move_in
from app.ui.bridge.profiles import ProfilesBridge

LATER = time.time() + 90_000
clean = ProfilesBridge._cookie_draft


def cookie(name="sid", domain=".shop.example", **more):
    return {"name": name, "value": "v", "domain": domain, "path": "/", "expirationDate": LATER, **more}


def parse(text):
    parts = text.split(":")
    return {"proxy_host": parts[0], "proxy_port": int(parts[1])} if len(parts) >= 2 and parts[1].isdigit() else {}


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "Shop 10_cookies.json").write_text(json.dumps([cookie(), cookie("a"), cookie(domain="mail.example")]), encoding="utf-8")
    (tmp_path / "Shop 2.txt").write_text(f"# Netscape HTTP Cookie File\n.shop.example\tTRUE\t/\tTRUE\t{int(LATER)}\tsid\tv\n", encoding="utf-8")
    (tmp_path / "Old.json").write_text(json.dumps([cookie(expirationDate=5)]), encoding="utf-8")
    (tmp_path / "Broken.json").write_text("{oops", encoding="utf-8")
    (tmp_path / "Picture.txt").write_bytes(b"\xff\xfe\x00\xd8")
    (tmp_path / "readme.md").write_text("no", encoding="utf-8")
    return tmp_path


def test_every_file_is_shown_with_what_it_will_become(folder):
    rows = move_in.read([folder], clean, ["shop 2"])
    assert [row["name"] for row in rows] == ["Broken", "Old", "Picture", "shop 2", "Shop 10"]
    good = {row["name"]: row for row in rows if not row["problem"]}
    assert set(good) == {"shop 2", "Shop 10"} and good["shop 2"]["exists"] and not good["Shop 10"]["exists"]
    assert len(good["Shop 10"]["cookies"]) == 3 and good["Shop 10"]["sites"] == "shop.example, mail.example"
    assert "expired" in rows[1]["problem"] and "not a text" in rows[2]["problem"]


def test_two_files_cannot_become_one_profile(tmp_path):
    for name in ("Anna.json", "cookies_anna.json"):
        (tmp_path / name).write_text(json.dumps([cookie()]), encoding="utf-8")
    assert [bool(row["problem"]) for row in move_in.read([tmp_path], clean, [])] == [False, True]


@pytest.mark.parametrize("stem, name", [("Shop 1", "Shop 1"), ("cookies-anna", "anna"), ("Анна.cookies", "Анна"), ("cookies", "cookies"), ("a  b ", "a b")])
def test_names(tmp_path, stem, name):
    assert (move_in.profile_name(tmp_path / f"{stem}.json") or stem) == name


def test_an_empty_folder_is_explained(tmp_path):
    with pytest.raises(ValueError, match="no .json"):
        move_in.read([tmp_path], clean, [])


def test_proxies_by_order_and_by_name():
    rows = [{"name": "A", "problem": ""}, {"name": "Bad", "problem": "x"}, {"name": "B b", "problem": ""}]
    assert move_in.with_proxies(rows, "", parse) == {}
    assert {k: v["proxy_host"] for k, v in move_in.with_proxies(rows, "1.1.1.1:80\n\n2.2.2.2:80", parse).items()} == {"A": "1.1.1.1", "B b": "2.2.2.2"}
    assert {k: v["proxy_host"] for k, v in move_in.with_proxies(rows, "b B; 2.2.2.2:80", parse).items()} == {"B b": "2.2.2.2"}
    for wrong, words in (("1.1.1.1:80", "1 proxies for 2"), ("A;1.1.1.1:80\n2.2.2.2:80", "every line"), ("Bad;1.1.1.1:80", "Line 1"), ("A;what", "Line 1"), ("A;1.1.1.1:80\na;1.1.1.1:81", "second proxy")):
        with pytest.raises(ValueError, match=words):
            move_in.with_proxies(rows, wrong, parse)


class Browser:
    def __init__(self, refuses=()):
        self.refuses, self.jar = refuses, []

    async def add_cookies(self, cookies):
        if any(row["name"] in self.refuses for row in cookies):
            raise ValueError("bad cookie")
        self.jar += cookies


def give(folder, browser):
    return asyncio.run(waiting_cookies.apply(folder, browser, logging.getLogger("test")))


def test_waiting_cookies_are_given_once(tmp_path):
    browser = Browser()
    assert give(tmp_path, browser) == 0
    waiting_cookies.leave(tmp_path / "p", [{"name": "a", "domain": "x", "path": "/", "value": "1"}, {"name": "b", "domain": "x", "path": "/", "value": "1", "expires": 5}])
    waiting_cookies.leave(tmp_path / "p", [{"name": "a", "domain": "x", "path": "/", "value": "2"}])
    assert give(tmp_path / "p", browser) == 1 and browser.jar[0]["value"] == "2"
    assert give(tmp_path / "p", browser) == 0 and not (tmp_path / "p" / waiting_cookies.NAME).exists()


def test_one_refused_cookie_does_not_lose_the_others(tmp_path):
    rows = [{"name": name, "domain": "x", "path": "/", "value": "1"} for name in "abc"]
    waiting_cookies.leave(tmp_path, rows)
    browser = Browser(refuses="b")
    assert give(tmp_path, browser) == 2 and [row["name"] for row in browser.jar] == ["a", "c"]
    waiting_cookies.leave(tmp_path, rows)
    with pytest.raises(RuntimeError):
        give(tmp_path, Browser(refuses="abc"))
    assert (tmp_path / waiting_cookies.NAME).exists()  # kept for another try


def test_waiting_cookies_are_visible_in_the_profile(tmp_path, monkeypatch):
    from app.storage import db
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    db.db_add_account({"name": "Anna", "_browser_engine": "native"})
    waiting_cookies.leave(db.checked_profile_dir_for_email("Anna"), clean(json.dumps([cookie()])))
    assert [row["name"] for row in ProfilesBridge._read_cookie_rows("Anna")] == ["sid"]


class Team:
    """The part of the server client that moving needs."""

    def __init__(self, fail_on=""):
        self.rows, self.addresses, self.fail_on = [{"id": "1", "name": "Anna"}], [{"id": "p1", "value": "socks5://a:1"}], fail_on

    def profiles(self):
        return list(self.rows)

    def proxies(self):
        return list(self.addresses)

    def create_proxy(self, payload):
        self.addresses.append({"id": f"p{len(self.addresses) + 1}", **payload})
        return self.addresses[-1]

    def update_proxy(self, identifier, payload):
        next(row for row in self.addresses if row["id"] == identifier).update(payload)

    def create_profile(self, payload):
        if payload["name"] == self.fail_on:
            raise RuntimeError("503 away")
        self.rows.append({"id": str(len(self.rows) + 1), **payload})
        return self.rows[-1]

    def update_profile(self, identifier, payload):
        next(row for row in self.rows if row["id"] == identifier).update(payload)


MOVED = [{"name": name, "cookies": [name]} for name in ("anna", "Boris", "Clara")]
ADDRESSES = {"anna": "socks5://a:1", "Boris": "socks5://b:1", "Clara": "socks5://b:1"}


def test_moving_to_a_team():
    team, left = Team(), {}
    assert move_in.to_team(team, MOVED, ADDRESSES, "native", lambda profile, cookies: left.__setitem__(profile["id"], cookies)) == 3
    assert [(row["name"], row.get("proxy_id")) for row in team.rows] == [("Anna", "p1"), ("Boris", "p2"), ("Clara", "p2")] and len(team.addresses) == 2
    assert left == {"1": ["anna"], "2": ["Boris"], "3": ["Clara"]} and team.rows[1]["browser_engine"] == "native"


def test_after_a_failure_the_same_files_can_be_moved_again():
    team, left = Team(fail_on="Clara"), []
    keep = lambda profile, cookies: left.append(profile["name"])  # noqa: E731
    with pytest.raises(ValueError, match="Moved 2 of 3 .*503"):
        move_in.to_team(team, MOVED, {}, "camoufox", keep)
    team.fail_on = ""
    move_in.to_team(team, MOVED, {}, "camoufox", keep)
    assert [row["name"] for row in team.rows] == ["Anna", "Boris", "Clara"] and left[-1] == "Clara"
