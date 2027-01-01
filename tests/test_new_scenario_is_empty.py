"""New opens an empty scenario: the steps of the one that was open must not get into it."""
from types import SimpleNamespace

import pytest

from app.ui.bridge import scenarios as module


@pytest.fixture
def bridge(monkeypatch):
    kept = {"Demo": SimpleNamespace(name="Demo", description="old", steps=[{"action": "start", "tag": "Start"}, {"action": "goto", "tag": "A", "value": "https://a.example"}])}
    monkeypatch.setattr(module, "server_enabled", lambda: False)
    subject = module.ScenariosBridge.__new__(module.ScenariosBridge)
    shown = []

    def save(name, steps, description):
        kept[name] = SimpleNamespace(name=name, description=description, steps=[dict(step) for step in steps])
    for name, value in {"_ensure_allowed": lambda role: True, "_list_scenarios": lambda: list(kept.values()), "_save_scenario": save, "_get_scenario": kept.get,
                        "refresh": lambda: None, "_emit_message": lambda text: None, "_rebuild_steps_model": lambda: None,
                        "_set_selected": lambda scenario: shown.append((scenario.name, len(scenario.steps)))}.items():
        monkeypatch.setattr(module.ScenariosBridge, name, staticmethod(value) if name != "_set_selected" else staticmethod(value), raising=False)
    return subject, kept, shown


def test_the_new_one_is_shown_with_its_own_single_step(bridge):
    subject, kept, shown = bridge
    subject.createScenario()
    name = next(name for name in kept if name != "Demo")
    assert shown == [(name, 1)] and len(kept["Demo"].steps) == 2
    subject.createScenario()
    assert len(kept) == 3 and shown[-1][1] == 1
