"""An unexpected error in a handler is written down and told; the program stays."""
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.ui import survive

CODE = """
import sys
from PyQt6.QtCore import QCoreApplication, QTimer
from app.ui import survive
app = QCoreApplication([])
if sys.argv[1] == "with": survive.install(lambda text: print("TOLD", flush=True))
def wrong(): raise ValueError("x")
QTimer.singleShot(0, wrong); QTimer.singleShot(50, wrong); QTimer.singleShot(200, lambda: (print("ALIVE", flush=True), app.quit()))
app.exec()
"""


def run(how):
    root = Path(survive.__file__).resolve().parents[2]
    return subprocess.run([sys.executable, "-c", CODE, how], cwd=root, env={**os.environ, "PYTHONPATH": str(root)}, capture_output=True, text=True, timeout=60)


def test_the_program_stays_and_says_it_once():
    done = run("with")
    assert done.returncode == 0 and done.stdout.split() == ["TOLD", "ALIVE"]


def test_without_it_the_process_ends():
    done = run("without")
    assert done.returncode != 0 and "ALIVE" not in done.stdout  # when this changes in PyQt the module is not needed


def wrong(kind=ValueError):
    try:
        raise kind("x")
    except BaseException as error:
        return type(error), error, error.__traceback__


def test_a_flood_is_not_written_down(caplog):
    told = []
    survivor = survive.Survivor(told.append)
    with caplog.at_level(logging.ERROR):
        for _ in range(50):
            survivor(*wrong())
    assert len(caplog.records) == 3 and told == [survive.TOLD] and "ValueError" in caplog.text


def test_a_broken_message_changes_nothing_and_the_end_is_the_end(monkeypatch):
    def broken(text):
        raise RuntimeError("no window")
    survive.Survivor(broken)(*wrong())
    ended = []
    monkeypatch.setattr(sys, "__excepthook__", lambda *given: ended.append(given[0]))
    survive.Survivor(broken)(*wrong(KeyboardInterrupt))
    assert ended == [KeyboardInterrupt]


@pytest.mark.parametrize("error, kind", [(OSError(28, "No space left on device"), "full"), (PermissionError(13, "Permission denied"), "forbidden")])
def test_a_known_reason_is_named_and_told_again_soon(monkeypatch, error, kind):
    now = [100.0]
    monkeypatch.setattr(survive.time, "monotonic", lambda: now[0])
    told = []
    survivor = survive.Survivor(told.append)
    for moment in (100.0, 101.0, 105.0):
        now[0] = moment
        survivor(type(error), error, None)
    assert told == [survive.KNOWN[kind]] * 2
