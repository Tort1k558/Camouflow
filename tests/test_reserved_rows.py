"""The list asks about every row; the answer must not cost disk access for every reserved profile."""
import threading
from types import SimpleNamespace

from app.storage import db
from app.ui.bridge.operations import OperationsBridge


def test_answers_are_cheap_and_follow_changes(monkeypatch):
    calls, real = [], db.profile_dir_for_email
    monkeypatch.setattr(db, "profile_dir_for_email", lambda name: (calls.append(name), real(name))[1])
    fake = SimpleNamespace(_reservation_lock=threading.RLock(), _reserved=set())
    busy = lambda name: OperationsBridge.isReserved(fake, name)  # noqa: E731
    assert not busy("A") and calls == []
    fake._reserved.update(f"Shop {n}" for n in range(100))
    assert busy("Shop 5") and busy("shop 5") and not busy("Other")
    calls.clear()
    assert not any(busy(f"Row {n}") for n in range(200)) and len(calls) == 200
    fake._reserved.discard("Shop 5")
    assert not busy("Shop 5") and busy("Shop 6")
