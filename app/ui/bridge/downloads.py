"""Progress of the browser download at the first launch, for QML."""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal

from app.core import engine_download


class DownloadBridge(QObject):
    changed = pyqtSignal()
    _reported = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._state = {}
        self._reported.connect(self._update)
        engine_download.listen(self._reported.emit)

    def _update(self) -> None:
        state = engine_download.state()
        if state != self._state:
            self._state = state
            self.changed.emit()

    @pyqtProperty(bool, notify=changed)
    def active(self) -> bool:
        return bool(self._state)

    @pyqtProperty(int, notify=changed)
    def percent(self) -> int:
        return int(self._state.get("percent") or 0)

    @pyqtProperty(str, notify=changed)
    def text(self) -> str:
        if not self._state:
            return ""
        name, stage, size = self._state["name"], self._state.get("stage", ""), self._state.get("megabytes") or 0
        if stage == "Downloading" and self._state.get("update"):
            return f"Updating {name}: {self.percent}% of {size} MB. Open profiles are not touched"
        if stage == "Downloading":
            return f"Downloading {name}: {self.percent}%" + (f" of {size} MB" if size else "") + ". Needed only once"
        if stage == "Reconnecting":
            return f"Connection lost at {self.percent}%, continuing the download of {name}..."
        return f"{stage} {name}..."
