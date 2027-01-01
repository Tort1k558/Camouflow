"""The same proxy, however it is written, does not go to two profiles."""
import json

import pytest

from app.services import profile_bulk as subject
from app.services.proxy_text import proxy_fields
from app.storage import db

ONE, SAME, TWO = "socks5://u:p@203.0.113.5:1080", "203.0.113.5:1080:u:p", "203.0.113.6:1080:u:p"


@pytest.fixture
def workspace(monkeypatch):
    rows = {f"Shop {number}": {"name": f"Shop {number}"} for number in (1, 2, 3)}
    kept = {"proxy_pools": json.dumps({"G": {"proxies": [{"value": value, "assigned_to": ""} for value in (ONE, SAME, TWO)]}})}
    monkeypatch.setattr(db, "db_get_accounts", lambda: list(rows.values()))
    monkeypatch.setattr(db, "db_change_accounts", lambda changes: [rows[name].update(value) for name, value in changes.items()])
    monkeypatch.setattr(db, "db_get_setting", kept.get)
    monkeypatch.setattr(db, "db_set_setting", kept.__setitem__)
    return rows


def hosts(rows):
    return [row.get("proxy_host") for row in rows.values()]


def test_two_spellings_are_one_proxy(workspace):
    assert subject.groups(proxy_fields) == [{"name": "G", "free": 2}]
    with pytest.raises(ValueError, match="G has 2 free proxies for 3 profiles"):
        subject.set_proxies(list(workspace), "G", proxy_fields)
    assert hosts(workspace) == [None, None, None]
    subject.set_proxies(["Shop 1", "Shop 2"], "G", proxy_fields)
    assert hosts(workspace) == ["203.0.113.5", "203.0.113.6", None]
    assert subject.groups(proxy_fields) == [{"name": "G", "free": 0}]


def test_one_written_by_hand_is_taken_too(workspace):
    workspace["Shop 3"].update(proxy_fields(SAME))
    subject.set_proxies(["Shop 1"], "G", proxy_fields)
    assert workspace["Shop 1"]["proxy_host"] == "203.0.113.6"


def test_a_profile_keeps_its_own_and_its_twin_is_not_given(workspace):
    subject.set_proxies(["Shop 1"], "G", proxy_fields)
    subject.set_proxies(["Shop 1", "Shop 2"], "G", proxy_fields)
    assert hosts(workspace) == ["203.0.113.5", "203.0.113.6", None]


def test_another_login_is_another_proxy():
    assert subject.identity(proxy_fields(ONE)) == subject.identity(proxy_fields(SAME)) != subject.identity(proxy_fields("203.0.113.5:1080:u-2:p"))
    assert subject.identity({}) is None
