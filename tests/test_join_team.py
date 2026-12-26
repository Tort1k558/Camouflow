"""Join my team: the window to sign in opens by itself once, and after it the profiles are shown."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ui.bridge import user as module
from app.ui.bridge.user import UserBridge


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setattr(module, "get_server_session", lambda: SimpleNamespace(enabled=False))
    monkeypatch.setattr(module, "db_set_setting", lambda *args: None)
    state = SimpleNamespace(setPage=Mock(), refreshAll=Mock())
    return SimpleNamespace(_login_wanted=True, _app_state=state, _set_auth_status=Mock(), loginSucceeded=Mock(), _notify=Mock(), refresh=Mock())


TEAMS = [{"id": "own", "name": "Mine"}, {"id": "work", "name": "Studio"}]


def test_once_and_then_the_profiles(desk):
    assert UserBridge.takeLoginWanted(desk) is True
    UserBridge._after_login(desk, {"team_id": "work", "teams": TEAMS})
    desk._app_state.setPage.assert_called_once_with("Profiles")
    desk._notify.assert_called_once_with("Cloud connected, team Studio")
    assert UserBridge.takeLoginWanted(desk) is False


def test_signing_in_on_the_page_of_the_account_stays_there(desk):
    desk._login_wanted = False
    assert UserBridge.takeLoginWanted(desk) is False
    UserBridge._after_login(desk, {"team_id": "work", "teams": TEAMS})
    desk._app_state.setPage.assert_not_called()


def test_without_a_team_the_invites_are_shown(desk):
    UserBridge.takeLoginWanted(desk)
    UserBridge._after_login(desk, {"team_id": "", "teams": []})
    desk._app_state.setPage.assert_not_called()


def test_who_is_signed_in_is_not_asked(desk, monkeypatch):
    monkeypatch.setattr(module, "get_server_session", lambda: SimpleNamespace(enabled=True))
    assert UserBridge.takeLoginWanted(desk) is False
