"""Scenarios, proxies and variables are added on the new computer; nothing there is replaced."""
import json

import pytest

from app.services import ip_change, workspace_move
from app.storage import db

PROXY, LINK = "socks5://10.0.0.1:1080:anna:pass", "https://provider.test/change?key=1"


@pytest.fixture
def computer(tmp_path, monkeypatch):
    """switch() makes a new empty computer."""
    state = {}

    def switch(name):
        state.clear()
        (tmp_path / name).mkdir()
        monkeypatch.setattr(db, "SCENARIOS_DIR", tmp_path / name)
    for module in (db, ip_change):
        monkeypatch.setattr(module, "db_get_setting", state.get)
    monkeypatch.setattr(db, "db_set_settings", state.update)
    switch("first")
    db.db_save_scenario("Main", [{"action": "run_scenario", "name": "Login"}], "text")
    db.db_save_scenario("Login", [{"action": "goto", "value": "https://shop.test"}])
    state.update({"proxy_pools": json.dumps({"Home": {"proxies": [{"value": PROXY, "name": "P", "assigned_to": "Shop", "last_check": {"ip": "1.1.1.1"}}, {"value": "10.0.0.2:1080", "assigned_to": "Left behind"}]}}),
                  ip_change.SETTING: json.dumps({ip_change.key(PROXY): LINK}), "shared_variables": json.dumps({"city": "Warsaw", "own": "old"}), "stages_json": json.dumps(["shop"]),
                  "python_script_approvals": json.dumps({"x": True}), "server_token": "SECRET-TOKEN", "ai_api_key": "SECRET-KEY"})
    folder = tmp_path / "folder"
    folder.mkdir()
    workspace_move.save(folder)
    switch("second")
    return state, folder


def test_an_empty_computer_gets_everything_and_twice_changes_nothing(computer):
    state, folder = computer
    assert workspace_move.restore(folder, {"Shop": "Shop (2)"}) == {"scenarios": 2, "proxies": 2, "variables": 2}
    rows = json.loads(state["proxy_pools"])["Home"]["proxies"]
    assert [(row["value"], row["assigned_to"]) for row in rows] == [(PROXY, "Shop (2)"), ("10.0.0.2:1080", "")] and "last_check" not in rows[0]
    assert ip_change.link_for(PROXY) == LINK and json.loads(state["stages_json"]) == ["shop"]
    assert workspace_move.restore(folder, {}) == {"scenarios": 0, "proxies": 0, "variables": 0} and len(db.db_get_scenarios()) == 2


def test_own_things_win(computer):
    state, folder = computer
    db.db_save_scenario("Login", [{"action": "log", "value": "mine"}])
    state.update({"shared_variables": json.dumps({"own": "new"}), "proxy_pools": json.dumps({"Mine": {"proxies": [{"value": "10.0.0.1:1080:anna:pass", "assigned_to": "Me"}]}})})
    assert workspace_move.restore(folder, {"Shop": "Shop"}) == {"scenarios": 2, "proxies": 1, "variables": 1}
    scenarios = {s.name: s.steps for s in db.db_get_scenarios()}
    assert scenarios["Login"][0]["value"] == "mine" and scenarios["Login (2)"][0]["action"] == "goto" and scenarios["Main"][0]["name"] == "Login (2)"
    assert json.loads(state["shared_variables"]) == {"own": "new", "city": "Warsaw"}
    assert json.loads(state["proxy_pools"])["Mine"]["proxies"][0]["assigned_to"] == "Me"


def test_keys_of_the_program_and_approvals_stay_behind(computer):
    state, folder = computer
    text = (folder / workspace_move.FILE).read_text(encoding="utf-8")
    assert "SECRET" not in text and "approval" not in text
    workspace_move.restore(folder, {})
    assert "python_script_approvals" not in state


@pytest.mark.parametrize("text", ["", "{", "[]", '{"schema": 2}', '{"schema": 1, "scenarios": {}, "proxies": {}, "links": {}, "variables": {}, "tags": []}'])
def test_a_damaged_file_changes_nothing(computer, text):
    state, folder = computer
    (folder / workspace_move.FILE).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="cannot be read"):
        workspace_move.restore(folder, {})
    assert state == {} and db.db_get_scenarios() == []
