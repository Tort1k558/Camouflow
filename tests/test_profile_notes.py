import json
import zipfile
from types import SimpleNamespace

import pytest

from app.services import profile_backup
from app.storage import db
from app.ui.bridge import profiles
from app.ui.bridge.profiles import ProfilesBridge


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    settings = {}
    monkeypatch.setattr(profiles, "db_get_setting", settings.get)
    monkeypatch.setattr(profiles, "db_set_setting", settings.__setitem__)
    db.db_add_account({"name": "Shop", "stage": "eu"})
    bridge = SimpleNamespace(_ensure_allowed=lambda role: True, _form_error=ProfilesBridge._form_error, _parse_proxy_value=ProfilesBridge._parse_proxy_value,
                             _settings_dict=lambda value: value or {}, _emit_message=lambda text: None, _mutate=lambda work, *args: work(None))
    return tmp_path, bridge


def save(bridge, original="Shop", **form):
    ProfilesBridge.saveProfileForm(bridge, original, json.dumps({"name": original, "stage": "eu", "engine": "camoufox", **form}))
    return db.db_get_accounts()[0]


def test_note_survives_renaming_and_can_be_removed(workspace):
    _, bridge = workspace
    assert save(bridge, note="  pays on Friday\nask Anna ")["_notes"] == "pays on Friday\nask Anna"
    assert save(bridge, name="Store")["_notes"] == "pays on Friday\nask Anna"
    assert save(bridge, "Store", note="")["_notes"] == ""


def test_too_long_note_is_explained():
    assert "5000" in ProfilesBridge._form_error({"name": "Shop", "note": "x" * 5001})
    assert ProfilesBridge._form_error({"name": "Shop", "note": "x" * 5000}) == ""


def test_note_is_not_a_scenario_variable(workspace, monkeypatch):
    from app.services import scenario_engine

    def start(self, **kwargs):
        self.profile_root, self.profile_name = workspace[0], kwargs["profile_name"]

    monkeypatch.setattr(scenario_engine.BrowserInterface, "__init__", start)
    executor = scenario_engine.ScenarioExecutor({"name": "Shop", "_notes": "secret", "city": "Warsaw"}, "", SimpleNamespace(name="S", steps=[]))
    assert executor.variables["city"] == "Warsaw" and "secret" not in executor.variables.values()


def test_archive_contains_the_note_only_with_secrets(workspace):
    root, bridge = workspace
    save(bridge, note="my password hint")
    for secrets in (False, True):
        target = root / f"{secrets}.zip"
        profile_backup.export_profile("Shop", target, False, secrets)
        with zipfile.ZipFile(target) as archive:
            text = "".join(archive.read(name).decode("utf-8", "ignore") for name in archive.namelist())
        assert ("my password hint" in text) is secrets


@pytest.mark.parametrize("supported", [True, False])
def test_team_notes_are_kept_by_the_server_only_when_it_can(monkeypatch, supported):
    from app.ui.bridge import profiles as module
    row = {"id": "8f14e45f-ceea-467f-a0e6-1b2c3d4e5f60", "name": "Shop", "group_name": "Default", "browser_engine": "camoufox", "settings": {}, "proxy_id": None, **({"note": "old", "label": "check"} if supported else {})}
    sent = []
    client = SimpleNamespace(session=SimpleNamespace(url="https://s.test", team_id="0b2c9a52-5f0e-4a53-9a51-7f2f0d5f6a11"), proxies=lambda: [], profiles=lambda: [row], update_profile=lambda key, body: sent.append(body))
    bridge = SimpleNamespace(_parse_proxy_value=module.ProfilesBridge._parse_proxy_value, _server_client=lambda: client)
    account = module.ProfilesBridge._server_accounts(bridge, client)[0]
    assert account["_notes"] == ("old" if supported else "") and account["_label"] == ("check" if supported else "")
    form = {"note": " call Anna ", "label": "ready"}
    written = {field: str(form[field]).strip() for field in ("note", "label")} if "note" in account["_server_profile"] else {}
    assert written == ({"note": "call Anna", "label": "ready"} if supported else {})
    assert module.LABELS["blocked"] == ("Blocked", "bad")
