"""Ten profiles opened at once from one address used to go without a word."""
from types import SimpleNamespace

import pytest

from app.ui.bridge import profiles

PROXY = {"proxy_scheme": "socks5", "proxy_host": "192.0.2.5", "proxy_port": 1080}


def bridge_for(monkeypatch, enabled=True, allowed=None):
    settings = {profiles.MANY_DIRECT: allowed}
    monkeypatch.setattr(profiles, "db_get_setting", settings.get)
    monkeypatch.setattr(profiles, "db_set_setting", settings.__setitem__)
    accounts = {"a": {}, "b": {}, "c": PROXY, "busy": {}}
    bridge = SimpleNamespace(shared_ip=SimpleNamespace(enabled=enabled), _cached_account=accounts.get, actionState=lambda name: {"startAllowed": name != "busy"})
    return lambda names: profiles.ProfilesBridge.openWithoutProxy(bridge, names), lambda: profiles.ProfilesBridge.allowWithoutProxy(bridge)


@pytest.mark.parametrize("names, count", [(["a", "b", "c"], 2), (["a", "c"], 0), (["a", "a"], 0), (["a", "busy"], 0), ([], 0)])
def test_two_and_more_are_asked_about(monkeypatch, names, count):
    assert bridge_for(monkeypatch)[0](names) == count


def test_the_answer_is_kept_and_the_switch_of_the_question_works(monkeypatch):
    ask, allow = bridge_for(monkeypatch)
    allow()
    assert ask(["a", "b"]) == 0 and bridge_for(monkeypatch, enabled=False)[0](["a", "b"]) == 0
