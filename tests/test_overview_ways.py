"""The overview shows three ways to automate until there is a scenario of one's own."""
from types import SimpleNamespace

import pytest

from app.services.ai_agent.templates import DEMO_SCENARIO_NAME
from app.ui.bridge import dashboard


@pytest.mark.parametrize("names, expected", [([], False), ([DEMO_SCENARIO_NAME], False), (["Prices"], True), ([DEMO_SCENARIO_NAME, "Prices"], True)])
@pytest.mark.parametrize("kind", [dict, SimpleNamespace])  # from the server and from this computer
def test_the_built_in_example_is_not_an_own_scenario(monkeypatch, names, expected, kind):
    monkeypatch.setattr(dashboard.DashboardBridge, "refresh", lambda self: None)
    monkeypatch.setattr(dashboard, "server_enabled", lambda: False)
    bridge = dashboard.DashboardBridge(SimpleNamespace(countsChanged=SimpleNamespace(connect=lambda *_: None), modelChanged=SimpleNamespace(connect=lambda *_: None), live_browsers=lambda: {}))
    assert bridge.automated is False
    bridge._apply_refresh(([], [kind(name=name, steps=[]) for name in names], {}, [], []))
    assert bridge.automated is expected
