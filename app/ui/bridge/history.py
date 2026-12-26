"""The history of one profile, and other profiles that sites saw from the same address."""

from __future__ import annotations

import threading
import time

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.storage import db, profile_history

TITLES = {"open": "Opened", "close": "Closed", "exit": "IP changed", "proxy": "Proxy changed", "proxy_password": "Password of the proxy changed", "name": "Renamed",
          "tag": "Tag changed", "browser": "Browser changed", "note": "Note changed", "settings": "Settings changed", "variables": "Variables changed"}
GROUPS = {"open": "work", "close": "work", "exit": "address", "proxy": "address", "proxy_password": "address"}
SHOWN = 500


def moment(stamp: int) -> str:
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(stamp))


def rows_of(events: list) -> list:
    """Newest first, in the words of the window."""
    rows = []
    for event in reversed(events[-SHOWN:]):
        kind = event["kind"]
        if kind not in TITLES:
            continue
        before, after = str(event.get("before") or ""), str(event.get("after") or "")
        if kind == "open":
            after = str(event.get("exit") or "") or ("Address unknown" if event.get("proxy") else "Without a proxy")
            if event.get("exit") and event.get("proxy") is False:
                after += ", without a proxy"
        elif kind == "exit":
            after = str(event.get("exit") or "")
        elif kind == "close":
            after = ""  # the window shows the seconds in its language
        elif event.get("names"):
            after = ", ".join(map(str, event["names"]))
        rows.append({"time": moment(event["time"]), "title": TITLES[kind], "before": before, "after": after, "change": "before" in event,
                     "group": GROUPS.get(kind, "change"), "program": event.get("by") == "program", "seconds": int(event.get("seconds") or 0) if kind == "close" else -1})
    return rows


class HistoryBridge(QObject):
    changed = pyqtSignal()
    _loaded = pyqtSignal(str, object)

    def __init__(self, profiles, parent=None):
        super().__init__(parent)
        self._profiles, self._name, self._data = profiles, "", {}
        self._loaded.connect(self._show)

    @pyqtProperty("QVariant", notify=changed)
    def data(self):
        return self._data

    @pyqtSlot(str)
    def load(self, name: str) -> None:
        accounts = [(str(row.get("name") or ""), row.get("_storage_scope")) for row in self._profiles._accounts_cache]
        self._name, self._data = name, {"name": name, "loading": True, "rows": [], "addresses": []}
        self.changed.emit()

        def work() -> None:
            histories = {}
            for other, scope in accounts:
                try:
                    histories[other] = profile_history.read(db.profile_storage_to_read(other, scope))
                except (OSError, ValueError):
                    continue
            events = histories.pop(name, [])
            others = {}
            for other, rows in histories.items():
                for ip in profile_history.addresses(rows):
                    others.setdefault(ip, []).append(other)
            total = profile_history.summary(events)
            seen = sorted(profile_history.addresses(events).items(), key=lambda item: -item[1]["last"])
            data = {"name": name, "loading": False, "openings": total["openings"], "worked": total["seconds"], "rows": rows_of(events),
                    "addresses": [{"exit": row["exit"], "last": moment(row["last"]), "times": row["times"], "others": ", ".join(others.get(ip, [])[:5])} for ip, row in seen[:50]]}
            try:
                self._loaded.emit(name, data)
            except RuntimeError:
                pass  # the program is gone
        threading.Thread(target=work, daemon=True, name="profile-history").start()

    def _show(self, name: str, data: object) -> None:
        if name == self._name:
            self._data = data
            self.changed.emit()
