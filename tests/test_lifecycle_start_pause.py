"""Processes that replace each other during a start are one browser; after it a missing process means closed."""
import logging
import sys
import threading
import time

import pytest

from app.core import browser_lifecycle as module


@pytest.mark.skipif(sys.platform != "win32", reason="the watchdog looks at Windows processes")
@pytest.mark.parametrize("starting", [True, False])
def test_the_pause_between_two_processes(monkeypatch, starting):
    seen, closed = [], []
    alive = {"now": True}
    monkeypatch.setattr(module.time, "sleep", lambda _: threading.Event().wait(0.01))
    kind = module.BrowserLifecycleManager
    life = kind.__new__(kind)
    life.__dict__.update(profile_name="p", logger=logging.getLogger("t"), _resource_provider=None, _memory_limit_mb=0, _close_callbacks=[lambda: closed.append(1)], _process_exit_callbacks=[],
                         _resource_callbacks=[seen.append], _closed_notified=False, _process_exited_notified=False, _process_watchdog_started=False, starting=starting)
    life._lookup_profile_processes = lambda: [{"pid": 1, "memory": 1}] if alive["now"] else []

    def wait(condition, seconds=3):
        end = time.monotonic() + seconds
        while not condition() and time.monotonic() < end:
            threading.Event().wait(0.01)
        return condition()
    life.start_process_watchdog()
    assert wait(lambda: seen)
    alive["now"] = False
    if not starting:
        assert wait(lambda: closed)
        return
    assert not wait(lambda: closed, 0.3)
    alive["now"], count = True, len(seen)
    life.starting = False
    assert wait(lambda: len(seen) > count) and not closed
    alive["now"] = False
    assert wait(lambda: closed)
