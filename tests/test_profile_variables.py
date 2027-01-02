"""Variables of a profile: only what the person has, and what is deleted stays deleted."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ui.bridge import profiles


def bridge_for(account, updates=None, client=None):
    bridge = SimpleNamespace(_ensure_allowed=lambda _: True, _cached_account=lambda _: account, _emit_message=Mock(), operations=None,
                             _mutate=lambda work, names=(): work(client))
    bridge.getProfileVariables = lambda name: profiles.ProfilesBridge.getProfileVariables(bridge, name)
    return bridge


def test_the_state_of_a_team_profile_is_not_a_variable():
    account = {"name": "a", "status": "idle", "lock_user_id": "", "lock_expires_at": "", "extra_fields": {"password": "x"}, "_server_profile": {"id": "1"}}
    assert json.loads(bridge_for(account).getProfileVariables("a")) == {"password": "x"}


def test_a_deleted_variable_does_not_come_back(monkeypatch):
    account = {"name": "a", "level": "gold", "password": "x", "extra_fields": {"level": "gold", "password": "x"}}
    saved = Mock()
    monkeypatch.setattr(profiles, "db_update_account", saved)
    profiles.ProfilesBridge.saveProfileVariables(bridge_for(account), "a", json.dumps({"password": "y"}))
    updates = saved.call_args.args[1]
    assert updates["extra_fields"] == {"password": "y"} and updates["password"] == "y" and updates["__delete_keys__"] == ["level"]


@pytest.mark.parametrize("text", ['{"a": "1",}', "[1]", "words"])
def test_a_mistake_in_the_text_saves_nothing(monkeypatch, text):
    saved = Mock()
    monkeypatch.setattr(profiles, "db_update_account", saved)
    bridge = bridge_for({"name": "a"})
    profiles.ProfilesBridge.saveProfileVariables(bridge, "a", text)
    assert not saved.called and "mistake" in bridge._emit_message.call_args.args[0]
