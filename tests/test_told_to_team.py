"""An error of a run goes to the team without the folders of the person."""
import pytest

from app.services.server_client import ServerClient, outside


@pytest.mark.parametrize("text, expected", [
    ("Element not found (artifacts: C:\\Users\\Ivan Petrov\\AppData\\Local\\CamouFlow\\outputs\\runs\\a (2)\\b)", "Element not found"),
    ("No such file: 'D:/Users/ivan/x.csv'", "No such file: '<home>/x.csv'"), ("[Errno 2] 'C:\\\\Users\\\\ivan\\\\a.txt'", "[Errno 2] '<home>\\\\a.txt'"),
    ("The site was not found: shop.example", "The site was not found: shop.example"), ("", ""), (None, None), (5, 5)])
def test_folders_are_removed(text, expected):
    assert outside(text) == expected


def test_it_is_done_for_every_run(monkeypatch):
    sent = []
    client = ServerClient.__new__(ServerClient)
    client.session = type("S", (), {"team_id": "t", "url": "http://x"})()
    monkeypatch.setattr(client, "request", lambda method, path, payload=None, **_: sent.append(payload), raising=False)
    client.create_scenario_run({"logs": {"note": "C:\\Users\\ivan\\x"}, "scenario_name": "s"})
    client.update_scenario_run("1", {"status": "failed", "error": "bad (artifacts: C:\\Users\\ivan\\y)", "duration_ms": 5})
    assert "ivan" not in str(sent) and sent[1] == {"status": "failed", "error": "bad", "duration_ms": 5} and sent[0]["scenario_name"] == "s"
