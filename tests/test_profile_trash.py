import json
import time
from types import SimpleNamespace

import pytest

from app.services import profile_trash as trash
from app.storage import db
from app.ui.bridge import profiles
from app.ui.bridge.profiles import ProfilesBridge


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "settings/accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    (tmp_path / "settings").mkdir()
    monkeypatch.setattr(profiles, "server_enabled", lambda: False)
    settings = {}
    for module in (db, profiles):
        monkeypatch.setattr(module, "db_get_setting", settings.get)
        monkeypatch.setattr(module, "db_set_setting", settings.__setitem__)
    settings["proxy_pools"] = json.dumps({"home": {"proxies": [{"value": "a:1", "assigned_to": "Shop"}]}})
    return SimpleNamespace(root=tmp_path, settings=settings)


def make(name, session="", **extra):
    db.db_add_account({"name": name, **extra})
    if session:
        (db.profile_dir_for_email(name) / "cloakbrowser").mkdir(parents=True)
        (db.profile_dir_for_email(name) / "cloakbrowser/Cookies").write_text(session, encoding="utf-8")


def session(name):
    path = db.profile_dir_for_email(name) / "cloakbrowser/Cookies"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def names():
    return [row["name"] for row in db.db_get_accounts()]


def bridge():
    return SimpleNamespace(_ensure_allowed=lambda role: True, _mutate=lambda work, *args: work(None), _emit_message=lambda text: None)


def test_new_profile_with_the_same_name_starts_clean():
    make("profile1", "old session")
    ProfilesBridge.deleteProfile(bridge(), "profile1")
    ProfilesBridge.createProfile(bridge(), "cloakbrowser")
    assert names() == ["profile1"] and session("profile1") == ""


def test_files_left_by_an_older_version_are_set_aside():
    make("profile1", "old session")
    db.db_delete_account("profile1")
    ProfilesBridge.createProfile(bridge(), "cloakbrowser")
    assert session("profile1") == ""
    item = trash.items()[0]
    assert item["leftover"] and item["days_left"] == -1
    assert trash.restore(item["id"]) == "profile1 restored" and session("profile1 restored") == "old session"
    assert db.db_get_accounts()[1]["_browser_engine"] == "cloakbrowser"


def test_deleted_profile_returns_with_everything(workspace):
    make("Shop", "mine", _notes="text", proxy_host="1.2.3.4", proxy_pool="home")
    ProfilesBridge.deleteProfile(bridge(), "Shop")
    assert names() == [] and json.loads(workspace.settings["proxy_pools"])["home"]["proxies"][0]["assigned_to"] == ""
    item = trash.items()[0]
    assert (item["name"], item["days_left"], item["leftover"]) == ("Shop", 30, False)
    assert trash.restore(item["id"]) == "Shop"
    row = db.db_get_accounts()[0]
    assert session("Shop") == "mine" and row["_notes"] == "text" and row["proxy_host"] == "1.2.3.4" and not row.get("proxy_pool")
    assert trash.items() == []


def test_making_room_does_not_touch_a_living_profile():
    make("\u041c\u0430\u0433\u0430\u0437\u0438\u043d", "alive")
    trash.make_room("\u0420\u0435\u043a\u043b\u0430\u043c\u0430")  # the same folder name after transliteration
    assert session("\u041c\u0430\u0433\u0430\u0437\u0438\u043d") == "alive" and trash.items() == []


def test_failed_deletion_changes_nothing(monkeypatch):
    make("Shop", "mine")

    def fail(name):
        raise OSError("disk full")
    monkeypatch.setattr(db, "db_delete_account", fail)
    with pytest.raises(OSError):
        trash.delete("Shop")
    assert names() == ["Shop"] and session("Shop") == "mine" and trash.items() == []


def test_open_browser_blocks_deletion(monkeypatch):
    make("Shop", "mine")
    original = type(db.PROFILES_DIR).rename

    def busy(self, target):
        if self == db.profile_dir_for_email("Shop"):
            raise PermissionError("in use")
        return original(self, target)
    monkeypatch.setattr(type(db.PROFILES_DIR), "rename", busy)
    with pytest.raises(ValueError, match="Close its browser"):
        trash.delete("Shop")
    assert names() == ["Shop"] and session("Shop") == "mine" and trash.items() == []


def test_only_expired_profiles_are_removed(monkeypatch):
    make("Old", "a")
    trash.delete("Old")
    make("Left", "b")
    db.db_delete_account("Left")
    trash.make_room("Left")
    monkeypatch.setattr(trash.time, "time", lambda now=time.time(): now + 29 * 86400)
    assert trash.remove_expired() == 0
    monkeypatch.setattr(trash.time, "time", lambda now=time.time(): now + 31 * 86400)
    assert trash.remove_expired() == 1 and [item["name"] for item in trash.items()] == ["Left"]


@pytest.mark.parametrize("identifier", ["", "..", "../profiles", "a" * 31, "A" * 32])
def test_identifier_cannot_point_elsewhere(identifier):
    for action in (trash.restore, trash.remove):
        with pytest.raises(ValueError):
            action(identifier)


def test_damaged_entry_is_skipped(workspace):
    folder = workspace.root / "trash" / ("b" * 32)
    folder.mkdir(parents=True)
    (folder / "entry.json").write_text("{", encoding="utf-8")
    assert trash.items() == []
