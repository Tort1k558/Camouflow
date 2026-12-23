"""Which team opens after signing in."""
import pytest

from app.services import server_client
from app.services.server_client import ServerClient, ServerClientError, ServerSession

OWN, STUDIO = {"id": "own", "name": "Ivan"}, {"id": "studio", "name": "Studio"}


@pytest.fixture
def sign_in(monkeypatch):
    saved = {}
    monkeypatch.setattr(server_client, "save_server_session", lambda **values: saved.update(values))

    def run(teams, work=None, last=("", "")):
        monkeypatch.setattr(server_client, "get_server_session", lambda: ServerSession(True, "https://camouflow.site", "", "", last[1], last[0]))

        def request(self, method, path, payload=None, **_):
            if path.endswith("/login"):
                return {"access_token": "a", "refresh_token": "r"}
            if path.endswith("/teams"):
                return teams
            assert path.endswith("/context")
            if work is None:
                raise ServerClientError("away")
            return {"teams": [{"id": key, "profiles": value, "scenarios": 0} for key, value in work.items()]}
        monkeypatch.setattr(ServerClient, "request", request)
        result = ServerClient().login("https://camouflow.site", "ivan@test.local", "password")
        assert saved["team_id"] == result["team_id"]
        return result["team_id"]
    return run


def test_an_invited_person_opens_the_team_with_profiles(sign_in):
    assert sign_in([OWN, STUDIO], {"own": 0, "studio": 8}) == "studio"


def test_the_team_used_last_is_kept_only_for_the_same_person(sign_in):
    assert sign_in([OWN, STUDIO], {"own": 0, "studio": 8}, last=("Ivan@test.local", "own")) == "own"
    assert sign_in([OWN, STUDIO], {"own": 0, "studio": 8}, last=("other@test.local", "own")) == "studio"
    assert sign_in([OWN, STUDIO], {"own": 0, "studio": 8}, last=("ivan@test.local", "left")) == "studio"


def test_sign_in_works_without_numbers_and_without_teams(sign_in):
    assert sign_in([OWN, STUDIO]) == "own"
    assert sign_in([OWN, STUDIO], {"own": 0, "studio": 0}) == "own"
    assert sign_in([STUDIO]) == "studio"
    assert sign_in([]) == ""
