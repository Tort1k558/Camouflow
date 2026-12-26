"""The window about a proxy that does not work: when it appears and what its buttons do."""
from types import SimpleNamespace

import pytest

from app.ui.bridge import proxy_trouble as module

ERROR = module.FAILED + "Wrong login or password"


@pytest.fixture
def desk(monkeypatch):
    done = []
    account = {"name": "Shop", "proxy_scheme": "http", "proxy_host": "203.0.113.5", "proxy_port": 80, "proxy_user": "anna", "proxy_password": "synthetic-secret", "proxy_pool": "home"}
    profiles = SimpleNamespace(_cached_account=lambda name: account, _parse_proxy_value=None, _ensure_allowed=lambda role: True, refresh=lambda: None, startProfile=lambda name: done.append(("open", name)))
    proxies = SimpleNamespace(refresh=lambda: None, _store_local_check=lambda *args: done.append(("mark", args[0], args[1], args[2]["status"])))
    bulk = SimpleNamespace(working=lambda pool, parse: 2, values_of=lambda name, pool: ["value"], set_proxies=lambda names, pool, parse, another: done.append(("give", names, pool, another)))
    monkeypatch.setattr(module, "profile_bulk", bulk)
    monkeypatch.setattr(module, "get_server_session", lambda: SimpleNamespace(enabled=False))
    bridge = module.ProxyTroubleBridge(SimpleNamespace(notify=lambda text: done.append(("say", text)), setPage=lambda page: done.append(("page", page))), profiles, proxies)
    bridge.done, bridge.account, bridge.bulk = done, account, bulk
    return bridge


def test_the_reason_without_the_password(desk):
    assert desk.ask("Shop", ERROR)
    assert desk.question == {"name": "Shop", "reason": "Wrong login or password", "address": "http://203.0.113.5:80", "group": "home", "free": 2}
    assert desk.done == [("mark", "home", "value", "fail")]


def test_other_failures_and_a_second_profile_do_not_ask(desk):
    assert not desk.ask("Shop", "Page crashed") and desk.question == {}
    assert desk.ask("Shop", ERROR) and not desk.ask("Mail", ERROR) and desk.question["name"] == "Shop"


def test_another_proxy_and_open(desk):
    desk.ask("Shop", ERROR)
    desk.done.clear()
    desk.another()
    assert desk.done == [("give", ["Shop"], "home", True), ("open", "Shop")] and desk.question == {}


def test_when_the_last_free_one_was_taken_meanwhile(desk):
    def none_left(*args, **kwargs):
        raise ValueError("home has 0 free proxies")
    desk.ask("Shop", ERROR)
    desk.done.clear()
    desk.bulk.set_proxies = none_left
    desk.another()
    assert desk.done == [("say", "home has 0 free proxies")]


def test_again_settings_and_close(desk):
    wanted = []
    desk.settingsWanted.connect(wanted.append)
    for press in (desk.again, desk.settings, desk.close):
        desk.ask("Shop", ERROR)
        desk.done.clear()
        press()
        assert desk.question == {}
        if press == desk.again:
            assert desk.done == [("open", "Shop")]
    assert wanted == ["Shop"] and desk.done == []


class Team:
    def __init__(self, broken=False):
        self.broken = broken
        self.people = [{"id": "p1", "name": "Shop", "proxy_id": "1"}, {"id": "p2", "name": "Mail", "proxy_id": "4"}]
        self.rows = [{"id": "1", "group_name": "home", "assigned_profile_id": "p1", "status": "failed"}, {"id": "2", "group_name": "home", "status": "failed"}, {"id": "3", "group_name": "far"},
                     {"id": "4", "group_name": "home"}, {"id": "5", "group_name": "home", "status": "active"}]  # 4 is in use although it is not marked

    def profiles(self):
        return self.people

    def proxies(self):
        return self.rows

    def update_proxy(self, identity, changes):
        next(row for row in self.rows if row["id"] == identity).update(changes)

    def update_profile(self, identity, changes):
        if self.broken:
            raise RuntimeError("no connection")
        next(row for row in self.people if row["id"] == identity).update(changes)

    def owners(self):
        return {row["id"]: row.get("assigned_profile_id") or "" for row in self.rows}


def test_a_team_gives_a_free_working_one_of_the_same_group():
    team = Team()
    assert module.replace_in_team(team, "Shop", "home") is None
    assert team.people[0]["proxy_id"] == "5" and team.owners() == {"1": "", "2": "", "3": "", "4": "", "5": "p1"}
    assert "no free" in module.replace_in_team(team, "Shop", "home") and team.people[0]["proxy_id"] == "5"


def test_a_break_in_the_middle_leaves_everything_as_it_was():
    team = Team(broken=True)
    with pytest.raises(RuntimeError):
        module.replace_in_team(team, "Shop", "home")
    assert team.people[0]["proxy_id"] == "1" and team.owners() == {"1": "p1", "2": "", "3": "", "4": "", "5": ""}


def test_the_window_in_a_team(desk, monkeypatch):
    import threading
    told, heard = [], threading.Event()
    monkeypatch.setattr(module, "get_server_session", lambda: SimpleNamespace(enabled=True))
    monkeypatch.setattr(module, "ServerClient", lambda session: SimpleNamespace(check_proxy=lambda *args: (told.append(args), heard.set())))
    desk.account["_server_proxy"] = {"id": "1", "value": "http://x"}
    desk._proxies._pools_cache = {"home": {"proxies": [{"id": "1", "assigned_to": "p1"}, {"id": "2", "last_check": {"status": "fail"}}, {"id": "5", "last_check": {"status": "ok"}}, {"id": "6"}]}}
    assert desk.ask("Shop", ERROR) and desk.question["free"] == 2 and heard.wait(5)
    assert told[0][0] == "1" and told[0][1]["ok"] is False and told[0][1]["error"] == "Wrong login or password"
    assert desk.done == []  # the lists of this computer are not touched
