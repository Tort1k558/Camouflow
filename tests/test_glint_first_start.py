"""Glint arrives at the first start of a profile, once for several profiles, and never instead of a browser chosen by hand."""
import threading
import time
from types import SimpleNamespace

import pytest

from app.core import engine_download, glint_install


@pytest.fixture
def desk(monkeypatch):
    state = SimpleNamespace(ready=False, installs=0, busy=0, fail=None, seen=[])

    def resolve(settings):
        if settings.get("executable_path"):
            raise ValueError("The browser file does not exist")
        if not state.ready:
            raise ValueError(glint_install.NOT_INSTALLED)
        return "chrome.exe"

    def install(progress, stage, cancelled=None):
        if state.busy:
            state.busy -= 1
            state.ready = not state.busy  # the other installation has ended
            raise ValueError(glint_install.ALREADY)
        if state.fail:
            raise state.fail
        state.installs += 1
        stage("Downloading")
        progress(50, 100)
        state.seen.append(engine_download.state("native"))
        time.sleep(0.1)
        stage("Checking and unpacking")
        state.seen.append(engine_download.state("native"))
        state.ready = True
    monkeypatch.setattr(glint_install, "resolve_executable", resolve)
    monkeypatch.setattr(glint_install, "install", install)
    monkeypatch.setattr(engine_download.time, "sleep", lambda seconds: threading.Event().wait(min(seconds, 0.05)))
    return state


def test_several_profiles_share_one_download(desk):
    threads = [threading.Thread(target=engine_download.prepare_glint, args=({},)) for _ in range(4)]
    [thread.start() for thread in threads]
    [thread.join(5) for thread in threads]
    assert desk.installs == 1 and [(row["name"], row["stage"], row["percent"]) for row in desk.seen] == [("Glint", "Downloading", 50), ("Glint", "Unpacking", 100)]
    assert engine_download.state("native") == {}
    engine_download.prepare_glint({})
    assert desk.installs == 1


def test_the_button_was_pressed_before(desk):
    desk.busy = 3
    engine_download.prepare_glint({})
    assert desk.ready and desk.installs == 0


def test_a_browser_chosen_by_hand_is_not_replaced(desk):
    with pytest.raises(ValueError, match="does not exist"):
        engine_download.prepare_glint({"executable_path": "D:/gone.exe"})
    assert desk.installs == 0


@pytest.mark.parametrize("error", [OSError("Cannot download Glint: ConnectError"), ValueError("The downloaded package differs from the published one")])
def test_a_failure_is_told_once(desk, error):
    desk.fail = error
    with pytest.raises(RuntimeError, match="Glint was not installed: "):
        engine_download.prepare_glint({})
    assert engine_download.state("native") == {}


def test_files_that_disappear_are_not_downloaded_for_ever(desk, monkeypatch):
    taken = []

    def install(progress, stage, cancelled=None):  # it ends well, and the antivirus takes the files away
        taken.append(1)
        assert len(taken) < 3
    monkeypatch.setattr(glint_install, "install", install)
    with pytest.raises(RuntimeError, match="An antivirus may have removed them"):
        engine_download.prepare_glint({})
    assert taken == [1] and engine_download.state("native") == {}
