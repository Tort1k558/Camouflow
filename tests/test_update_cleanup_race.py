"""The remains of an old update are never removed while a new one is being unpacked into the same folder."""
import threading
import time
from types import SimpleNamespace

from app import updater
from app.ui.bridge.updates import UpdateBridge


def test_preparing_waits_for_the_cleanup(monkeypatch, tmp_path):
    order, done = [], threading.Event()

    def clean(_folder):
        time.sleep(0.3)
        order.append("cleaned")

    def prepare(*_, **__):
        order.append("prepared")
        return tmp_path
    monkeypatch.setattr(updater, "clean_up", clean)
    monkeypatch.setattr(updater, "prepare", prepare)
    fake = SimpleNamespace(running=False, _cleaning=None, _folder=tmp_path, _release=SimpleNamespace(version="9"), _busy=lambda: "", _error="", _stage="", _percent=0, _cancel=threading.Event(),
                           changed=SimpleNamespace(emit=lambda: None), _prepared=SimpleNamespace(emit=lambda *_: done.set()))
    UpdateBridge._clean_up(fake)
    UpdateBridge._install(fake)
    assert done.wait(5) and order == ["cleaned", "prepared"]
