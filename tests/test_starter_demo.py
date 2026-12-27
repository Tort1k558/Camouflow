"""First-run demo path: bridge behaviour without a browser or QML."""

from types import SimpleNamespace

import pytest

from app.services.ai_agent.templates import DEMO_SCENARIO_NAME
from app.ui.bridge import ai as ai_bridge


@pytest.fixture
def bridge(monkeypatch):
    stored = {"scenarios": {}, "accounts": []}
    calls = {"notify": [], "prepare": [], "selected": [], "refresh": 0}

    def save(name, steps, description=None):
        stored["scenarios"][name] = ai_bridge.db.Scenario(name, steps, description)

    monkeypatch.setattr(ai_bridge.db, "db_get_scenario", lambda name: stored["scenarios"].get(name))
    monkeypatch.setattr(ai_bridge.db, "db_save_scenario", save)
    monkeypatch.setattr(ai_bridge.db, "db_get_accounts", lambda: list(stored["accounts"]))
    monkeypatch.setattr(ai_bridge.db, "db_add_account", lambda account: stored["accounts"].append(account) or account)
    session = SimpleNamespace(enabled=False)
    monkeypatch.setattr(ai_bridge, "get_server_session", lambda: session)
    target = SimpleNamespace(
        busy=False,
        state=SimpleNamespace(notify=calls["notify"].append),
        scenarios=SimpleNamespace(refresh=lambda: calls.__setitem__("refresh", calls["refresh"] + 1),
                                  _set_selected=calls["selected"].append),
        operations=SimpleNamespace(prepareRun=calls["prepare"].append,
                                   profiles=SimpleNamespace(refresh=lambda: None)))
    run = lambda: ai_bridge.AIBridge.openStarterDemo(target)  # noqa: E731
    return SimpleNamespace(run=run, stored=stored, calls=calls, session=session, target=target)


def test_empty_workspace_gets_a_profile_and_the_demo_ready_to_queue(bridge):
    bridge.run()
    assert [account["name"] for account in bridge.stored["accounts"]] == ["Demo profile"]
    assert bridge.stored["accounts"][0]["browser_engine"] in ("native", "camoufox")  # the second without a video card
    scenario = bridge.stored["scenarios"][DEMO_SCENARIO_NAME]
    assert bridge.calls["selected"] == [scenario] and bridge.calls["prepare"] == ["Demo profile"]
    assert "press Run now" in bridge.calls["notify"][-1]


def test_existing_profile_and_scenario_are_reused_not_duplicated(bridge):
    bridge.stored["accounts"].append({"name": "Work", "browser_engine": "cloakbrowser"})
    bridge.run()
    edited = bridge.stored["scenarios"][DEMO_SCENARIO_NAME]
    edited.steps.append({"action": "log", "message": "user edit"})
    bridge.run()
    assert bridge.stored["accounts"] == [{"name": "Work", "browser_engine": "cloakbrowser"}]
    assert bridge.calls["prepare"] == ["Work", "Work"]
    assert bridge.stored["scenarios"][DEMO_SCENARIO_NAME].steps[-1]["message"] == "user edit"


@pytest.mark.parametrize("blocked", ["busy", "cloud"])
def test_demo_is_refused_while_busy_or_in_a_cloud_workspace(bridge, blocked):
    if blocked == "busy":
        bridge.target.busy = True
    else:
        bridge.session.enabled = True
    bridge.run()
    assert not bridge.stored["accounts"] and not bridge.stored["scenarios"] and not bridge.calls["prepare"]
    assert "idle local workspace" in bridge.calls["notify"][-1]
