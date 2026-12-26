"""Proxies of a team are checked from the computer of a person, and the server gets the result."""
import pytest

from app.services import proxy_health
from app.services.server_client import ServerClient, ServerClientError
from app.ui.bridge.proxies import ProxiesBridge

ENTRY = {"id": "7", "value": "http://anna:secret@203.0.113.5:8080"}


class Client:
    def __init__(self, answer):
        self.answer, self.sent = answer, []

    def check_proxy(self, identity, measured):
        self.sent.append((identity, measured))
        return self.answer


@pytest.mark.parametrize("probe, answer, sent, result", [
    ((True, 120, "", {"ip": "198.51.100.7", "country": "France", "country_code": "FR"}), {"status": "ok"},
     {"ok": True, "ms": 120, "error": "", "country": "FR", "ip": "198.51.100.7"}, (True, "")),
    ((False, None, "connect failed (http status 407)", {}), {"status": "fail", "error": "Wrong login or password"},
     {"ok": False, "ms": 0, "error": "Wrong login or password", "country": "", "ip": ""}, (False, "Wrong login or password")),
    ((False, 5, "", {}), {"status": "fail"}, {"ok": False, "ms": 5, "error": "No connection", "country": "", "ip": ""}, (False, "No connection")),
    ((True, 9, "", {}), {"status": "fail", "error": "Proxy changed during check; result discarded"},
     {"ok": True, "ms": 9, "error": "", "country": "", "ip": ""}, (False, "Proxy changed during check; result discarded")),
])
def test_the_result_goes_to_the_team(monkeypatch, probe, answer, sent, result):
    monkeypatch.setattr(proxy_health, "probe_proxy_endpoint", lambda value, timeout_s: probe)
    client = Client(answer)
    assert ProxiesBridge._check_for_team(client, ENTRY) == result
    assert client.sent == [("7", {"value": ENTRY["value"], **sent})]


def test_the_request(monkeypatch):
    seen = []
    client = ServerClient.__new__(ServerClient)
    client.session = type("Session", (), {"team_id": "t"})()
    monkeypatch.setattr(ServerClient, "request", lambda self, *args: seen.append(args) or {"status": "ok"})
    client.check_proxy("7", {"ok": True})
    client.check_proxy("7")
    assert seen == [("POST", "/api/v1/teams/t/proxies/7/check", {"ok": True}), ("POST", "/api/v1/teams/t/proxies/7/check", {})]


class Team:
    """Four requests at a time; the third new proxy hits a limit when `full`."""

    def __init__(self, full=False):
        self.rows, self.full = [{"id": "1", "value": "socks5://anna:pass@203.0.113.1:1080"}], full

    def proxies(self):
        return list(self.rows)

    def create_proxy(self, payload):
        if self.full and len(self.rows) >= 3:
            raise ServerClientError("Limit reached")
        row = {"id": str(len(self.rows) + 1), **payload}
        self.rows.append(row)
        return row


def test_only_new_proxies_are_added():
    team = Team()
    lines = ["203.0.113.1:1080:anna:pass", "http://203.0.113.2:8080", "http://203.0.113.2:8080", "http://203.0.113.3:8080"]
    added, problem = ProxiesBridge._add_for_team(team, lines, {"group_name": "g"})
    assert sorted(row["value"] for row in added) == ["http://203.0.113.2:8080", "http://203.0.113.3:8080"] and problem == "" and {row["group_name"] for row in added} == {"g"}


def test_a_refusal_stops_the_rest():
    team = Team(full=True)
    added, problem = ProxiesBridge._add_for_team(team, [f"http://203.0.113.{n}:8080" for n in range(10, 60)], {"group_name": "g"})
    assert problem == "Limit reached" and 2 <= len(added) <= 5
