import json
from types import SimpleNamespace

import pytest

from app.core import extensions
from app.storage import db
from app.ui.bridge import profiles
from app.ui.bridge.profiles import ProfilesBridge


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(extensions, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(profiles, "server_enabled", lambda: False)
    settings = {}
    monkeypatch.setattr(profiles, "db_get_setting", settings.get)
    monkeypatch.setattr(profiles, "db_set_setting", settings.__setitem__)
    rows = []
    for name, enabled, engines in (("common", True, ["camoufox", "native"]), ("off", False, ["camoufox"]), ("chrome", True, ["native"])):
        folder = tmp_path / "extensions" / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text("{}", encoding="utf-8")
        rows.append({"id": name, "name": name.title(), "folder": name, "enabled": enabled, "engines": engines})
    extensions._save(rows)
    db.db_add_account({"name": "Shop", "_browser_engine": "camoufox"})
    return SimpleNamespace(_ensure_allowed=lambda role: True, _form_error=ProfilesBridge._form_error, _parse_proxy_value=ProfilesBridge._parse_proxy_value,
                           _settings_dict=lambda value: value or {}, _emit_message=lambda text: None, _mutate=lambda work, *args: work(None),
                           _cached_account=lambda name: db.db_get_accounts()[0])


def loaded(engine="camoufox"):
    choice = (db.db_get_accounts()[0].get(db.browser_settings_key(engine)) or {}).get("extension_choice")
    return [path.replace("\\", "/").rsplit("/", 1)[1] for path in extensions.enabled_paths(engine, choice)]


def save(bridge, **form):
    ProfilesBridge.saveProfileForm(bridge, "Shop", json.dumps({"name": "Shop", "engine": "camoufox", **form}))


def test_profile_follows_the_common_list_until_it_has_its_own(workspace):
    assert loaded() == ["common"]
    save(workspace, extension_choice=["off"])
    assert loaded() == ["off"]
    extensions.set_enabled("common", False)
    assert loaded() == ["off"]
    save(workspace, extension_choice=[])
    assert loaded() == []
    save(workspace, extension_choice=None)
    extensions.set_enabled("common", True)
    assert loaded() == ["common"]


def test_form_shows_suitable_extensions_and_their_state(workspace):
    before = ProfilesBridge.getProfile(workspace, "Shop", "camoufox")
    assert before["own_extensions"] is False and [(row["name"], row["used"]) for row in before["extensions"]] == [("Common", True), ("Off", False)]
    save(workspace, extension_choice=["off"])
    after = ProfilesBridge.getProfile(workspace, "Shop", "camoufox")
    assert after["own_extensions"] is True and [(row["name"], row["used"]) for row in after["extensions"]] == [("Common", False), ("Off", True)]


def test_other_saves_keep_the_choice(workspace):
    save(workspace, extension_choice=["off"])
    save(workspace, note="text")
    assert loaded() == ["off"]


def test_unknown_or_unsuitable_choice_is_ignored(workspace):
    assert extensions.enabled_paths("camoufox", ["gone", "chrome"]) == []
    assert len(extensions.enabled_paths("camoufox", "damaged")) == 1
