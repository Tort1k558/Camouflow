"""A profile that returns from the trash and the proxy it had."""
import json

import pytest

from app.services import profile_bulk as subject
from app.services.proxy_text import proxy_fields
from app.storage import db

ONE = "203.0.113.5:1080:u:p"


@pytest.fixture
def workspace(monkeypatch):
    rows = {"Anna": {"name": "Anna", "proxy_pool": "", **proxy_fields(ONE)}, "Boris": {"name": "Boris"}}
    kept = {"proxy_pools": json.dumps({"G": {"proxies": [{"value": "socks5://u:p@203.0.113.5:1080", "assigned_to": ""}]}})}
    monkeypatch.setattr(db, "db_get_accounts", lambda: list(rows.values()))
    monkeypatch.setattr(db, "db_update_account", lambda name, changes: rows[name].update(changes))
    monkeypatch.setattr(db, "db_get_setting", kept.get)
    monkeypatch.setattr(db, "db_set_setting", kept.__setitem__)
    return rows, lambda: json.loads(kept["proxy_pools"])["G"]["proxies"][0]["assigned_to"]


def test_a_free_one_is_taken_back(workspace):
    rows, owner = workspace
    assert subject.take_back("Anna", proxy_fields) == "" and owner() == "Anna" and rows["Anna"]["proxy_pool"] == "G"


def test_one_that_was_given_away_is_told_and_kept(workspace):
    rows, owner = workspace
    rows["Boris"].update(proxy_fields(ONE))
    assert subject.take_back("Anna", proxy_fields) == "Boris" and owner() == "" and rows["Anna"]["proxy_host"] == "203.0.113.5"


def test_without_a_proxy_nothing_is_changed(workspace):
    rows, owner = workspace
    assert subject.take_back("Boris", proxy_fields) == "" and owner() == "" and "proxy_pool" not in rows["Boris"]
    assert subject.take_back("Nobody", proxy_fields) == ""
