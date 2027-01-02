"""A damaged setting is put aside and the program starts."""
import json

from app.storage import settings_care


def care(monkeypatch, kept):
    monkeypatch.setattr(settings_care.db, "db_get_setting", kept.get)
    monkeypatch.setattr(settings_care.db, "db_set_settings", kept.update)
    return settings_care.put_aside()


def test_what_cannot_be_read_is_kept_under_another_name(monkeypatch):
    good = json.dumps({"Default": {"proxies": []}})
    kept = {"proxy_pools": "{broken", "stages_json": "{}", "shared_variables": good, "remote_reports": "null", "language": "ru"}
    assert care(monkeypatch, kept) == ["proxies", "tags"]
    assert kept == {"proxy_pools": "", "proxy_pools_damaged": "{broken", "stages_json": "", "stages_json_damaged": "{}", "shared_variables": good, "remote_reports": "", "remote_reports_damaged": "null", "language": "ru"}
    assert care(monkeypatch, kept) == []


def test_good_settings_are_not_written_again(monkeypatch):
    monkeypatch.setattr(settings_care.db, "db_get_setting", {"proxy_pools": "{}"}.get)
    monkeypatch.setattr(settings_care.db, "db_set_settings", lambda values: 1 / 0)
    assert settings_care.put_aside() == []


def test_what_the_program_itself_writes_stays(monkeypatch, tmp_path):
    """Written by the real code, not by hand."""
    from types import SimpleNamespace

    from app.ui.bridge import settings as bridge

    kept = {"cloud_sync_workspace_v2": "0b6f-team", "cloud_sync_conflicts_v1": "[]", "python_script_approvals": json.dumps({"local": ["d"]}), "remote_reports": json.dumps({"1": {}}), "proxy_pools": json.dumps({"Default": {"proxies": []}})}
    monkeypatch.setattr(bridge, "db_get_setting", kept.get)
    made = SimpleNamespace(_load_vars=lambda: {}, _load_stages=lambda: [], _persist=lambda values: kept.update(values) or True, _emit_message=lambda text: None, refresh=lambda: None)
    bridge.SettingsBridge.saveVariable(made, "city", "list", "a\nb")
    before = dict(kept)
    assert care(monkeypatch, kept) == [] and kept == before and "shared_variables" in kept
