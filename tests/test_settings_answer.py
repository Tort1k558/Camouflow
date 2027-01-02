"""Whatever the settings say reaches the person, not only the log."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_messages_of_the_settings_are_shown():
    source = (ROOT / "app/ui/qml_app.py").read_text(encoding="utf-8-sig")
    calls = {ast.unparse(node) for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)}
    assert "self.settings.message.connect(self.state.notify)" in calls


def test_every_other_bridge_shows_its_own():
    for name in ("profiles", "scenarios", "proxies", "browser_settings", "user", "operations"):
        source = (ROOT / f"app/ui/bridge/{name}.py").read_text(encoding="utf-8-sig")
        assert source.count(".message.emit(") == 1 and ".notify(" in source, name  # one helper that does both
