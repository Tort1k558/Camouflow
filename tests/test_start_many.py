"""Many selected profiles are opened a few at a time and not beyond the memory of the computer."""
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from app.core import free_memory
from app.ui.bridge import profiles as module


@pytest.fixture
def kit(monkeypatch):
    application = QApplication.instance() or QApplication([])
    bridge = module.ProfilesBridge()
    said, started = [], []
    names = [f"P{n}" for n in range(8)]
    accounts = {name: {"name": name} for name in names}
    monkeypatch.setattr(bridge, "_cached_account", accounts.get)
    monkeypatch.setattr(bridge, "_render_accounts", lambda: None)
    monkeypatch.setattr(bridge, "_emit_message", said.append)
    monkeypatch.setattr(module, "room_for_browser", lambda: kit.room)

    def start(name):
        started.append(name)
        bridge._live_browsers[name] = SimpleNamespace(page=None)
    monkeypatch.setattr(bridge, "startProfile", start)
    kit = SimpleNamespace(bridge=bridge, said=said, started=started, names=names, room=True, application=application)
    yield kit
    bridge._live_browsers.clear()
    bridge._start_timer.stop()


def ready(kit, *names):
    for name in names:
        kit.bridge._live_browsers[name].page = object()


def test_three_start_together_and_the_rest_follow(kit):
    kit.bridge.startProfiles(kit.names)
    assert kit.started == ["P0", "P1", "P2"] and kit.bridge._start_timer.isActive()
    assert kit.bridge.actionState("P5")["status"] == "Waiting to open" and not kit.bridge.actionState("P5")["startAllowed"]
    kit.bridge._start_next()
    assert len(kit.started) == 3
    ready(kit, "P1")
    del kit.bridge._live_browsers["P0"]  # did not start; the queue goes on
    kit.bridge._start_next()
    assert kit.started[3:] == ["P3", "P4"]
    for _ in range(5):
        ready(kit, *kit.bridge._live_browsers)
        kit.bridge._start_next()
    assert kit.started == kit.names and not kit.bridge._start_timer.isActive()


def test_a_waiting_profile_can_be_taken_out(kit):
    kit.bridge.startProfiles(kit.names)
    assert kit.bridge.actionState("P6")["stopAllowed"]
    kit.bridge.stopProfiles(["P6", "P7"])
    assert kit.bridge._start_waiting == ["P3", "P4", "P5"] and kit.bridge._start_total == 6
    kit.bridge.startProfiles(["P7", "P3"])  # P3 already waits
    assert kit.bridge._start_waiting == ["P3", "P4", "P5", "P7"] and kit.bridge._start_total == 7


def test_opening_stops_when_memory_ends(kit):
    kit.bridge.startProfiles(kit.names)
    ready(kit, "P0", "P1", "P2")
    kit.room = False
    kit.bridge._start_next()
    assert len(kit.started) == 3 and kit.bridge._start_waiting == [] and "Opened 3 of 8" in kit.said[-1]


def test_the_first_browser_is_always_tried(kit):
    kit.room = False
    kit.bridge.startProfiles(["P0"])
    assert kit.started == ["P0"] and kit.said == []


def test_memory_is_measured(monkeypatch):
    free, total = free_memory.memory_mb() or (1, 2)
    assert 0 < free <= total
    for known, room in ((None, True), ((100, 8000), False), ((4000, 8000), True)):
        monkeypatch.setattr(free_memory, "memory_mb", lambda known=known: known)
        assert free_memory.room_for_browser() is room
