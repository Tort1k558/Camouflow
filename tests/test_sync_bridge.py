"""The synchronizer in the application: who takes part and when it ends."""
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication  # noqa: E402

from app.ui.bridge import window_sync as module  # noqa: E402

KEPT = []  # an application that is collected takes the Qt objects of later tests with it


@pytest.fixture
def kit(monkeypatch):
    KEPT.append(QApplication.instance() or QApplication([]))
    made, said = [], []

    class Work:
        def __init__(self, lead, followers, report, note):
            self.lead, self.followers, self.report, self.note, self.active, self.stops, self.error = lead, dict(followers), report, note, False, 0, None
            made.append(self)

        def start(self):
            if kit.fail:
                raise RuntimeError
            self.active = True

        def stop(self):
            self.active = False
            self.stops += 1

    monkeypatch.setattr(module, "WindowSync", Work)
    monkeypatch.setattr(module.threading, "Thread", lambda target, **_: SimpleNamespace(start=target))
    live = {name: SimpleNamespace(ready=name != "Slow") for name in ("A", "B", "C", "Slow")}
    profiles = SimpleNamespace(_live_browsers=live, canRun=True)
    bridge = module.SyncBridge(profiles, SimpleNamespace(notify=said.append))
    kit = SimpleNamespace(bridge=bridge, live=live, made=made, said=said, profiles=profiles, fail=False)
    yield kit
    bridge.shutdown()


def test_only_open_profiles_take_part(kit):
    kit.bridge.start("A", ["A", "B", "Slow", "Closed"])
    assert kit.bridge.active and not kit.bridge.busy and kit.bridge.lead == "A" and kit.bridge.followers == 1 and list(kit.made[0].followers) == ["B"]
    kit.bridge.start("B", ["B", "C"])
    assert len(kit.made) == 1  # one at a time


@pytest.mark.parametrize("lead, names", [("A", ["A"]), ("Slow", ["A", "B"]), ("Closed", ["A", "B"])])
def test_two_open_profiles_are_needed(kit, lead, names):
    kit.bridge.start(lead, names)
    assert not kit.bridge.active and "at least two" in kit.said[-1]


def test_problems_are_shown_and_disappear(kit):
    kit.bridge.start("A", ["B", "C"])
    kit.made[0].report("B", "Not found on the page: Buy")
    kit.made[0].note("Passwords and codes are not copied")
    assert kit.bridge.problems == [{"name": "B", "text": "Not found on the page: Buy"}] and "Passwords" in kit.bridge.note
    kit.made[0].report("B", "")
    assert kit.bridge.problems == []


def test_a_closed_follower_leaves_and_a_closed_leader_ends_it(kit):
    kit.bridge.start("A", ["B", "C"])
    del kit.live["C"]
    kit.bridge._check()
    assert kit.bridge.active and kit.bridge.followers == 1 and list(kit.made[0].followers) == ["B"]
    kit.live["A"] = SimpleNamespace(ready=True)  # opened again: another browser
    kit.bridge._check()
    assert not kit.bridge.active and kit.made[0].stops == 1 and "leading" in kit.said[-1]
    kit.made[0].report("B", "late")
    assert kit.bridge.problems == []


def test_stop_and_failed_start(kit):
    kit.bridge.start("A", ["B"])
    kit.bridge.stop()
    assert not kit.bridge.active and kit.made[0].stops == 1
    kit.fail = True
    kit.bridge.start("A", ["B"])
    assert not kit.bridge.active and not kit.bridge.busy and "did not start" in kit.said[-1]


def test_windows_side_by_side_leave_cloakbrowser_alone(kit, monkeypatch):
    from app.services import window_places

    asked = []
    monkeypatch.setattr(window_places, "arrange", lambda folders: asked.append(list(folders)) or len(folders))
    for name, engine in (("A", "native"), ("B", "cloakbrowser"), ("C", "camoufox")):
        kit.live[name].user_data_dir, kit.live[name].browser_engine = name, engine
    kit.bridge.arrange(["A"])
    assert not asked and "at least two" in kit.said[-1]
    kit.bridge.arrange(["A", "B", "C"])
    assert asked == [["A", "C"]] and "CloakBrowser" in kit.said[-1]
    kit.bridge.arrange(["A", "B"])
    assert len(asked) == 1  # one window has nothing to stand beside
    kit.bridge.start("C", ["A", "C"])
    kit.bridge.arrange([])
    assert asked[-1] == ["C", "A"]  # where the person works comes first


def test_every_profile_gets_the_line_beside_its_name(kit):
    given = []
    assert not kit.bridge.typeEach(["x"]) and kit.bridge.field() == ""
    kit.bridge.start("B", ["A", "B", "C"])
    work = kit.made[-1]
    work.field, work.each = "Name", lambda own, texts: given.append((own, texts)) or True
    assert kit.bridge.members == ["B", "A", "C"] and kit.bridge.field() == "Name"
    assert not kit.bridge.typeEach(["one", "two"]) and not given  # a line is missing
    assert kit.bridge.typeEach(["one", "two", "three"]) and given == [("one", {"A": "two", "C": "three"})]
