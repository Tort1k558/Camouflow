import json

import pytest

from app.services import profile_bulk as bulk
from app.services import profile_trash
from app.storage import db
from app.ui.bridge.profiles import ProfilesBridge

parse = ProfilesBridge._parse_proxy_value


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "settings/accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    (tmp_path / "settings").mkdir()
    settings = {}
    monkeypatch.setattr(db, "db_get_setting", settings.get)
    monkeypatch.setattr(db, "db_set_setting", settings.__setitem__)
    settings["proxy_pools"] = json.dumps({"home": {"proxies": [{"value": f"10.0.0.{n}:1080:u:p", "assigned_to": owner} for n, owner in ((1, "a"), (2, ""), (3, "other"), (4, ""))]},
                                          "empty": {"proxies": []}})
    for name in "abc":
        db.db_add_account({"name": name, "stage": "old"})
    db.db_update_account("a", {"proxy_host": "10.0.0.1", "proxy_port": 1080, "proxy_pool": "home"})
    return settings


def rows():
    return {row["name"]: row for row in db.db_get_accounts()}


def owners(settings):
    return [entry["assigned_to"] for entry in json.loads(settings["proxy_pools"])["home"]["proxies"]]


def test_tag_is_set_and_removed():
    assert bulk.set_tag(["a", "b"], " shops ") == 2
    assert [rows()[name]["stage"] for name in "abc"] == ["shops", "shops", "old"]
    bulk.set_tag(["a"], "")
    assert not rows()["a"]["stage"]


def test_every_profile_gets_its_own_proxy(workspace):
    assert bulk.groups(parse) == [{"name": "empty", "free": 0}, {"name": "home", "free": 2}]
    assert bulk.set_proxies(["a", "b", "c"], "home", parse) == 3
    hosts = [rows()[name]["proxy_host"] for name in "abc"]
    assert hosts == ["10.0.0.1", "10.0.0.2", "10.0.0.4"] and owners(workspace) == ["a", "b", "other", "c"]
    assert all(rows()[name]["proxy_pool"] == "home" for name in "abc")
    bulk.set_proxies(["a", "b"], "", parse)
    assert not rows()["a"].get("proxy_host") and owners(workspace) == ["", "", "other", "c"]


def test_too_few_proxies_change_nothing(workspace):
    before, accounts = workspace["proxy_pools"], rows()
    with pytest.raises(ValueError, match="0 free proxies for 2"):
        bulk.set_proxies(["b", "c"], "empty", parse)
    assert workspace["proxy_pools"] == before and rows() == accounts


def test_failure_in_the_middle_is_undone(workspace, monkeypatch):
    before, accounts, original, calls = workspace["proxy_pools"], rows(), db.db_set_setting, []

    def fail(key, value):
        calls.append(key)
        if len(calls) == 1:  # the profiles are already written, their proxy groups are not
            raise OSError("disk full")
        return original(key, value)
    monkeypatch.setattr(db, "db_set_setting", fail)
    with pytest.raises(OSError):
        bulk.set_proxies(["a", "b"], "", parse)
    assert workspace["proxy_pools"] == before and rows()["a"]["proxy_host"] == accounts["a"]["proxy_host"] and rows()["a"]["proxy_pool"] == "home"


def test_deleted_profiles_go_to_the_trash_and_free_their_proxies(workspace):
    assert bulk.delete(["a", "b"]) == 2
    assert list(rows()) == ["c"] and owners(workspace) == ["", "", "other", ""] and len(profile_trash.items()) == 2


def test_partial_deletion_is_reported(workspace, monkeypatch):
    original = profile_trash.delete

    def fail(name):
        if name == "b":
            raise ValueError("Files of b are in use")
        original(name)
    monkeypatch.setattr(profile_trash, "delete", fail)
    with pytest.raises(ValueError, match="1 of 3 profiles deleted. Files of b"):
        bulk.delete(["a", "b", "c"])
    assert sorted(rows()) == ["b", "c"] and owners(workspace)[0] == ""


@pytest.mark.parametrize("names", [[], ["gone"], ["a", "gone"]])
def test_outdated_selection_is_refused(names):
    for action in (lambda: bulk.set_tag(names, "x"), lambda: bulk.set_proxies(names, "", parse), lambda: bulk.delete(names)):
        with pytest.raises(ValueError):
            action()
    assert sorted(rows()) == ["a", "b", "c"]


def test_the_storage_is_free_between_two_deletions(monkeypatch):
    """The window reads settings under the same lock; it must not wait for all the profiles."""
    import threading
    original, seen = profile_trash.delete, []

    def look(name):
        def other():
            free = db._STORAGE_LOCK.acquire(timeout=1)
            seen.append(free)
            if free:
                db._STORAGE_LOCK.release()
        thread = threading.Thread(target=other)
        thread.start()
        thread.join()
        original(name)
    monkeypatch.setattr(profile_trash, "delete", look)
    assert bulk.delete(["a", "b", "c"]) == 3 and seen == [True] * 3


def home(workspace, **checks):
    pools = json.loads(workspace["proxy_pools"])
    for entry in pools["home"]["proxies"]:
        number = entry["value"].split(":")[0][-1]
        if number in checks.get("failed", ""):
            entry["last_check"] = {"status": "fail"}
    pools["home"]["proxies"].reverse()
    workspace["proxy_pools"] = json.dumps(pools)


def test_a_working_proxy_stays_with_its_profile(workspace):
    home(workspace)  # the one of "a" is the last in the group now
    bulk.set_proxies(["b", "a"], "home", parse)
    assert rows()["a"]["proxy_host"] == "10.0.0.1" and rows()["b"]["proxy_host"] in ("10.0.0.2", "10.0.0.4")


def test_one_that_does_not_work_is_replaced_by_a_working_one(workspace):
    home(workspace, failed="14")
    bulk.set_proxies(["a"], "home", parse)
    assert rows()["a"]["proxy_host"] == "10.0.0.2"


def test_another_one_is_another_one(workspace):
    bulk.set_proxies(["a"], "home", parse, another=True)
    assert rows()["a"]["proxy_host"] == "10.0.0.2" and owners(workspace) == ["", "a", "other", ""]


def test_a_proxy_given_by_hand_frees_the_one_from_the_group(workspace):
    bulk.set_proxy("a", parse("http://u:p@10.9.9.9:80"))
    assert (rows()["a"]["proxy_host"], rows()["a"]["proxy_scheme"], rows()["a"]["proxy_pool"]) == ("10.9.9.9", "http", "") and owners(workspace)[0] == ""
