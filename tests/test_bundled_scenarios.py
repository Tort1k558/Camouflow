import json
import re
from pathlib import Path

from app.services.ai_agent.templates import DEMO_SCENARIO_NAME, demo_scenario

BUNDLED = Path(__file__).resolve().parents[1] / "scenaries"


def test_only_the_self_contained_demo_is_seeded_into_new_workspaces():
    assert sorted(path.name for path in BUNDLED.iterdir()) == ["demo_scenario.json"]
    bundled = json.loads((BUNDLED / "demo_scenario.json").read_text(encoding="utf-8"))
    assert bundled == demo_scenario() and bundled["name"] == DEMO_SCENARIO_NAME


def test_demo_scenario_needs_no_network_inputs_or_credentials():
    scenario = demo_scenario()
    steps = scenario["steps"]
    assert [step["action"] for step in steps] == ["start", "goto", "wait_element", "extract_text", "write_file", "log"]
    assert [step["tag"] for step in steps] == ["Start", "Step1", "Step2", "Step3", "Step4", "Step5"]
    assert steps[1]["value"].startswith("data:text/html;charset=utf-8,")
    text = json.dumps(scenario)
    assert not re.search(r"https?://", text)
    # The only template variables are produced by the scenario itself.
    assert set(re.findall(r"\{\{\s*([\w.]+)\s*\}\}", text)) == {"catalog", "timestamp"}
    assert "_required_inputs" not in steps[0]
    assert not {step["action"] for step in steps} & {"type", "click", "pop_shared", "run_scenario", "python"}


def test_the_demo_comes_once_and_in_the_language_of_the_program(monkeypatch, tmp_path):
    from app.storage import db

    for name, place in (("SETTINGS_DIR", "settings"), ("PROFILES_DIR", "profiles"), ("SCENARIOS_DIR", "scenaries"), ("OUTPUTS_DIR", "outputs")):
        monkeypatch.setattr(db, name, tmp_path / place)
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "settings/accounts.json")
    monkeypatch.setattr(db, "SETTINGS_FILE", tmp_path / "settings/settings.json")
    monkeypatch.setenv("CAMOUFLOW_LANGUAGE", "ru")
    db.init_db()
    demo = tmp_path / "scenaries/demo_scenario.json"
    assert json.loads(demo.read_text(encoding="utf-8")) == demo_scenario("ru")
    demo.unlink()
    db.init_db()
    assert not list((tmp_path / "scenaries").iterdir())  # deleted by the person


def test_a_workspace_with_profiles_gets_nothing_new(monkeypatch, tmp_path):
    from app.storage import db

    for name, place in (("SETTINGS_DIR", "settings"), ("PROFILES_DIR", "profiles"), ("SCENARIOS_DIR", "scenaries"), ("OUTPUTS_DIR", "outputs")):
        monkeypatch.setattr(db, name, tmp_path / place)
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "settings/accounts.json")
    monkeypatch.setattr(db, "SETTINGS_FILE", tmp_path / "settings/settings.json")
    (tmp_path / "settings").mkdir()
    (tmp_path / "settings/accounts.json").write_text('[{"name": "A"}]', encoding="utf-8")
    db.init_db()
    assert not list((tmp_path / "scenaries").iterdir())
