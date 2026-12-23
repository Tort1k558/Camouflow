"""The team list shows each person's real role; saving is offered only after a change."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CODE = """
import sys, time
from PyQt6.QtCore import QObject, QUrl
from app.storage import db
from app.ui.qml_app import QmlApplication
db.init_db()
app = QmlApplication(["roles"])
app.engine.load(QUrl.fromLocalFile(str(app.root_dir / "Main.qml")))
window = app.engine.rootObjects()[0]
window.setWidth(1280); window.setHeight(900)
bridge = app.user
bridge.refresh = lambda: None

def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.app.processEvents(); time.sleep(0.01)

app.settings.startLocalMode()
app.state.setPage("User"); pump(1)
bridge._server_role = "owner"
roles = ["owner", "operator", "manager", "viewer"]
bridge._members_model.set_rows([{"id": r, "email": r + "@test.local", "full_name": "", "role": r, "last_seen": "", "is_superadmin": False} for r in roles])
app.state.set_cloud_context(enabled=True, available=True, email="a@test.local", team_id="t", team_name="T", role="owner", status="")
bridge.changed.emit(); pump(1)

def find(item, name, out):
    if item.objectName() == name: out.append(item)
    for child in item.childItems(): find(child, name, out)
    return out

combos = find(window.contentItem(), "memberRole", [])
saves = find(window.contentItem(), "memberSave", [])
print("ROLES", sorted(c.property("currentText") for c in combos), sum(bool(s.property("changed")) for s in saves), flush=True)
target = next(c for c in combos if c.property("currentText") == "operator")
target.setProperty("currentIndex", 2); pump(0.2)
print("CHANGED", sum(bool(s.property("changed")) for s in saves), flush=True)
import os; os._exit(0)
"""


def test_roles_in_the_team_list_are_real(tmp_path):
    env = {**os.environ, "CAMOUFLOW_DATA_DIR": str(tmp_path), "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, "-c", textwrap.dedent(CODE)], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    lines = [line for line in result.stdout.splitlines() if line.startswith(("ROLES", "CHANGED"))]
    assert lines == ["ROLES ['manager', 'operator', 'owner', 'viewer'] 0", "CHANGED 1"], result.stdout[-800:] + result.stderr[-1500:]
