"""The common table takes a run that finished after the window was last renewed."""
from types import SimpleNamespace

from app.ui.bridge.operations import OperationsBridge


def test_the_last_row_is_not_lost():
    def job(name, status, artifacts, launch="a" * 32, launched=5.0, workspace="w"):
        return {"id": name, "profile": name, "status": status, "artifacts": artifacts, "launch_id": launch, "launched": launched, "created": 1.0, "workspace": workspace}
    shown = [job("A", "success", "x"), job("B", "running", "")]
    queue = [job("B", "success", "y"), job("C", "success", "z", "b" * 32, 9.0, "another")]
    bridge = SimpleNamespace(_launch=shown, _workspace=lambda: "w", queue=SimpleNamespace(snapshot=lambda: queue))
    assert [(row["profile"], row["status"], row["artifacts"]) for row in OperationsBridge._launch_now(bridge)] == [("A", "success", "x"), ("B", "success", "y")]
