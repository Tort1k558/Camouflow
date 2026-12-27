"""The computer is held awake only while it is wanted and there is something to repeat."""
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QObject, pyqtSignal

from app import keep_awake
from app.ui.bridge import awake


class Operations(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.repeating = SimpleNamespace(rows=[])


@pytest.fixture
def desk(monkeypatch):
    saved, asked = {}, []
    monkeypatch.setattr(awake, "db_get_setting", saved.get)
    monkeypatch.setattr(awake, "db_set_setting", saved.__setitem__)
    monkeypatch.setattr(keep_awake, "ask", lambda on: asked.append(on) or True)
    return SimpleNamespace(saved=saved, asked=asked, operations=Operations())


def test_off_at_first_and_asked_only_when_something_changes(desk):
    bridge = awake.AwakeBridge(desk.operations)
    desk.operations.repeating.rows = [1]
    desk.operations.changed.emit()
    assert not bridge.enabled and desk.asked == []
    bridge.setEnabled(True)
    desk.operations.changed.emit()
    assert desk.asked == [True] and awake.AwakeBridge(desk.operations).enabled
    desk.asked.clear()
    desk.operations.repeating.rows = []
    desk.operations.changed.emit()
    desk.operations.changed.emit()
    assert desk.asked[0] is False and bridge.held is False


def test_windows_takes_the_request():
    assert keep_awake.ask(True) and keep_awake.ask(False)
