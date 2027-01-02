"""A nearly full disk is told once an hour, when a profile opens."""
from types import SimpleNamespace

import pytest

from app.ui.bridge import profiles


@pytest.mark.parametrize("free,times", [(50 * 2**20, 1), (2**30 - 1, 1), (2**30, 0), (200 * 2**30, 0)])
def test_told_once(monkeypatch, free, times):
    said, now = [], [1000.0]
    monkeypatch.setattr(profiles.shutil, "disk_usage", lambda _: SimpleNamespace(free=free))
    monkeypatch.setattr(profiles.QTimer, "singleShot", lambda _, work: work())
    monkeypatch.setattr(profiles, "time", SimpleNamespace(monotonic=lambda: now[0]))
    bridge = SimpleNamespace(_emit_message=said.append)
    for _ in range(3):
        profiles.ProfilesBridge._tell_about_disk(bridge)
    assert len(said) == times and all(f"{free // 2**20} MB" in text for text in said)
    now[0] += 3601
    profiles.ProfilesBridge._tell_about_disk(bridge)
    assert len(said) == 2 * times


def test_an_absent_disk_is_not_a_problem(monkeypatch):
    def gone(_):
        raise OSError
    monkeypatch.setattr(profiles.shutil, "disk_usage", gone)
    profiles.ProfilesBridge._tell_about_disk(SimpleNamespace(_emit_message=lambda _: pytest.fail("said")))
