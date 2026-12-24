"""Sign-ins move between two computers of one team."""
import asyncio
import logging
import sys
import time

import pytest

pytest.importorskip("cryptography")
from app.core import session_snapshot as snap
from app.services import team_sessions
from app.services.server_client import ServerClientError, ServerSession

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the team key is kept by Windows")
SOON = time.time() + 86400


def cookie(name, value, domain=".shop.example"):
    return {"name": name, "value": value, "domain": domain, "path": "/", "expires": SOON, "httpOnly": True, "secure": True, "sameSite": "Lax"}


class Server:
    """What the real routes do (server tests cover roles and locks)."""

    def __init__(self):
        self.key, self.rows, self.offline = None, {}, False
        self.session = ServerSession(True, "https://camouflow.site", "t", "r", "team", "a@test.local")

    def _up(self):
        if self.offline:
            raise ServerClientError("no connection")

    def session_key(self):
        self._up()
        return {"key_id": self.key, "sessions": sum(bool(row[1]) for row in self.rows.values())}

    def set_session_key(self, key_id, replaces):
        assert replaces == self.key
        self.key = key_id
        self.rows = {place: (revision, None) for place, (revision, _) in self.rows.items()}

    def delete_session_key(self):
        self.key = None

    def read_profile_session(self, profile_id, engine):
        self._up()
        revision, data = self.rows.get((profile_id, engine), (0, None))
        return {"revision": revision, "data": data}

    def save_profile_session(self, profile_id, engine, key_id, revision, data):
        self._up()
        assert key_id == self.key and revision > self.rows.get((profile_id, engine), (0, None))[0]
        self.rows[(profile_id, engine)] = (revision, data)


class Browser:
    """Keeps cookies like a real context."""

    def __init__(self):
        self.jar, self.pages = {}, []

    async def cookies(self):
        return list(self.jar.values())

    async def add_cookies(self, cookies):
        self.jar.update({(c["name"], c["domain"]): dict(c) for c in cookies})

    async def clear_cookies(self):
        self.jar.clear()

    def on(self, *_):
        pass


class Computer:
    def __init__(self, root, monkeypatch, server):
        self.root, self.monkeypatch, self.server, self.settings, self.notes = root, monkeypatch, server, {}, []
        self.browser = Browser()
        root.mkdir()

    def __enter__(self):
        self.monkeypatch.setattr(team_sessions.db, "db_get_setting", self.settings.get)
        self.monkeypatch.setattr(team_sessions.db, "db_set_setting", self.settings.__setitem__)
        self.monkeypatch.setattr(team_sessions, "browser_directory", lambda name, engine, scope: self.root)
        return self

    def __exit__(self, *_):
        pass

    def work(self, sign_in=(), sign_out=(), opens=True, account=None):
        with self:
            shared = team_sessions.begin(self.server, account or {"name": "Shop"}, "p1", self.notes.append)
            if opens:
                asyncio.run(self._browse(sign_in, sign_out))
            if shared:
                shared.finish()
        return {c["name"]: c["value"] for c in self.browser.jar.values()}

    async def _browse(self, sign_in, sign_out):
        keeper = snap.SessionKeeper(self.root, logging.getLogger("test"), False)
        await keeper.restore_cookies(self.browser)
        await self.browser.add_cookies(sign_in)
        for name in sign_out:
            self.browser.jar = {k: v for k, v in self.browser.jar.items() if k[0] != name}
        await keeper.start(self.browser, None)
        await keeper.finish()


@pytest.fixture
def people(tmp_path, monkeypatch):
    server = Server()
    anna, ivan = (Computer(tmp_path / name, monkeypatch, server) for name in ("anna", "ivan"))
    with anna:
        text = team_sessions.turn_on(server)
    with ivan:
        team_sessions.enter_key(server, text)
    return server, anna, ivan


def test_a_sign_in_and_a_sign_out_reach_the_other_person(people):
    server, anna, ivan = people
    assert anna.work([cookie("shop", "anna-1")]) == {"shop": "anna-1"}
    assert ivan.work([cookie("mail", "ivan-1")]) == {"shop": "anna-1", "mail": "ivan-1"}
    assert anna.work([cookie("shop", "anna-2")]) == {"shop": "anna-2", "mail": "ivan-1"}
    assert ivan.work(sign_out=["shop"]) == {"mail": "ivan-1"}
    assert anna.work() == {"mail": "ivan-1"}
    assert anna.notes == ivan.notes == []
    assert b"ivan-1" not in repr(server.rows).encode()


def test_joining_does_not_lose_own_sign_ins(people):
    server, anna, ivan = people
    anna.work([cookie("shop", "anna")])
    ivan.browser.jar = {("bank", ".b.example"): cookie("bank", "ivan", ".b.example"), ("shop", ".shop.example"): cookie("shop", "old")}
    assert ivan.work() == {"bank": "ivan", "shop": "anna"}


def test_a_browser_that_did_not_open_changes_nothing(people):
    server, anna, ivan = people
    anna.work([cookie("shop", "anna")])
    before = dict(server.rows)
    ivan.work(opens=False)
    assert server.rows == before
    assert ivan.work() == {"shop": "anna"}


def test_no_connection_does_not_stop_work_or_overwrite_later_work(people):
    server, anna, ivan = people
    anna.work([cookie("shop", "1")])
    ivan.work()
    server.offline = True
    assert anna.work([cookie("shop", "offline")]) == {"shop": "offline"}
    assert "sign-ins of this computer" in anna.notes[-1]
    server.offline = False
    ivan.work([cookie("shop", "ivan")])
    assert anna.work() == {"shop": "ivan"}


def test_a_new_key_locks_out_the_old_one(people):
    server, anna, ivan = people
    anna.work([cookie("shop", "1")])
    with anna:
        text = team_sessions.turn_on(server)
        assert team_sessions.status(server)["state"] == "ready" and team_sessions.key_text(server) == text
    anna.work([cookie("shop", "2")])
    assert ivan.work() == {} and "Enter the team key" in ivan.notes[-1]
    with ivan:
        assert team_sessions.status(server)["state"] == "need_key"
        with pytest.raises(ValueError):
            team_sessions.enter_key(server, "CFTEAM-WRONG")
        team_sessions.enter_key(server, text)
    assert ivan.work() == {"shop": "2"}


def test_nothing_happens_when_sharing_is_off_or_the_profile_forgets(people, tmp_path):
    server, anna, ivan = people
    with anna:
        team_sessions.turn_off(server)
        assert team_sessions.status(server)["state"] == "off"
    anna.work([cookie("shop", "1")])
    assert server.rows == {} and anna.notes == []
    server.key = "f" * 16
    anna.work([cookie("shop", "2")], account={"name": "Shop", "camoufox_settings": {"persistent_context": False}})
    assert server.rows == {} and anna.notes == []


def test_an_older_server_means_off(people):
    server, anna, _ = people

    def missing():
        raise ServerClientError("404: Not Found")
    server.session_key = missing
    with anna:
        assert team_sessions.status(server)["state"] == "unsupported"
        with pytest.raises(ValueError, match="does not support"):
            team_sessions.turn_on(server)
    anna.work([cookie("shop", "1")])
    assert anna.notes == []


def test_the_key_is_not_readable_in_the_settings(people):
    server, anna, _ = people
    with anna:
        text = team_sessions.key_text(server)
    assert text and text not in repr(anna.settings) and text.replace("-", "")[6:40] not in repr(anna.settings)


def test_another_account_on_the_same_computer_has_no_key(people):
    server, anna, _ = people
    with anna:
        server.session.email = "ivan@test.local"
        assert team_sessions.status(server)["state"] == "need_key"
        server.session.email = "A@Test.local"
        assert team_sessions.status(server)["state"] == "ready"
