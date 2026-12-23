import logging
import threading
import time
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QCoreApplication

from app.ui.bridge import logs
from app.ui.bridge.scenarios import ScenariosBridge


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    application = QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(logs, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(logs.LogsBridge, "_install_handler", lambda self: None)
    created = logs.LogsBridge()

    def settle(condition=lambda: False, seconds=3.0):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not condition():
            application.processEvents()
            time.sleep(0.005)
    settle(seconds=0.3)
    created.settle = settle
    return created


def rows(bridge):
    return [(row["level"], row["message"]) for row in bridge._rows]


def test_events_survive_reload_and_restart(bridge):
    bridge.report("Profile Shop created")
    bridge.report("Cannot start Shop: Proxy verification failed")
    expected = [("INFO", "Profile Shop created"), ("ERROR", "Cannot start Shop: Proxy verification failed")]
    assert rows(bridge) == expected and bridge.errorCount == 1
    assert all(row["time"][:5] == time.strftime("%m-%d") and len(row["time"]) == 14 for row in bridge._rows)
    bridge.clear()
    bridge.refresh()
    bridge.settle(lambda: len(bridge._rows) == 2)
    assert rows(bridge) == expected
    another = logs.LogsBridge()
    bridge.settle(lambda: len(another._rows) == 2)
    assert rows(another) == expected


def test_event_during_reload_is_not_lost(bridge):
    bridge.report("first")
    from_file = logs.LogsBridge._fetch_refresh(None)
    bridge._recent = []
    bridge.report("second")
    bridge._apply_refresh(from_file)
    assert rows(bridge) == [("INFO", "first"), ("INFO", "second")]


def test_background_threads_do_not_touch_the_table(bridge):
    threads = []
    bridge.modelChanged.connect(lambda: threads.append(threading.current_thread()))
    worker = threading.Thread(target=lambda: bridge.append("2026-12-23 10:00:00,123 WARNING from a thread", "WARNING"))
    worker.start()
    worker.join()
    assert bridge._rows == []
    bridge.settle(lambda: bool(bridge._rows))
    assert rows(bridge) == [("WARNING", "from a thread")] and threads == [threading.main_thread()]


def test_secrets_are_not_stored(bridge, tmp_path):
    bridge.report("Cannot start Shop: socks5://user:hunter2@192.0.2.1:1080 refused, token=abcdef")
    text = (tmp_path / "logs/app.log").read_text(encoding="utf-8")
    assert "hunter2" not in text and "abcdef" not in text and "hunter2" not in bridge.text and "Shop" in text and "192.0.2.1" in text


def test_traceback_is_one_event(bridge):
    try:
        raise RuntimeError("no window")
    except RuntimeError:
        record = logging.getLogger("x").makeRecord("x", logging.ERROR, "f", 1, "Browser session failed", (), __import__("sys").exc_info())
    bridge.append(logging.Formatter("%(asctime)s %(levelname)s %(message)s").format(record) + "\nextra\nRuntimeError: no window", "ERROR")
    bridge.refresh()
    bridge.settle(seconds=0.4)
    assert len(bridge._rows) == 1 and "Browser session failed" in bridge._rows[0]["message"] and bridge._rows[0]["message"].endswith("RuntimeError: no window")


def test_log_file_does_not_grow_forever(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(logs, "MAX_FILE", 200)
    for number in range(20):
        bridge.report(f"event {number}")
    files = sorted(path.name for path in (tmp_path / "logs").iterdir())
    assert files == ["app.log", "app.previous.log"] and all(path.stat().st_size < 400 for path in (tmp_path / "logs").iterdir())
    assert rows(bridge)[-1] == ("INFO", "event 19")


def test_market_scenario_is_described_in_words():
    steps = [{"action": "start"}, {"action": "goto", "url": "https://a.example"}, {"action": "compare", "left_var": "price", "op": "lt", "value": "5"},
             {"action": "python", "code": "print(1)"}, {"action": "write_file", "filename": "a.txt", "value": "{{price}}"}]
    double = SimpleNamespace(_selected_market={}, _market_steps=lambda row: steps, _title_for_step=lambda step, index: ScenariosBridge._title_for_step(None, step, index),
                             _subtitle_for_step=lambda step: ScenariosBridge._subtitle_for_step(None, step))
    described = ScenariosBridge.selectedMarketSteps.fget(double)
    assert [row["title"] for row in described] == ["Start scenario", "Open URL", "Compare / if", "Python script", "Write to file"]
    assert [row["detail"] for row in described][1:4] == ["https://a.example", "price is less than 5", "print(1)"]
    assert ScenariosBridge.selectedMarketWarnings.fget(double) == ["Runs Python code on this computer", "Writes to the outputs folder"]
