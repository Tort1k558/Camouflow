"""The switch "Open together with Windows"."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app import autostart, updater


class AutostartBridge(QObject):
    changed = pyqtSignal()

    def __init__(self, state: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self._state = state
        folder = updater.installation()
        self._program = folder / updater.PROGRAM if folder else None

    @pyqtProperty(bool, constant=True)
    def available(self) -> bool:
        return self._program is not None

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return self._program is not None and autostart.enabled(self._program)

    @pyqtSlot(bool)
    def setEnabled(self, on: bool) -> None:  # noqa: N802
        if self._program is not None:
            try:
                autostart.set_enabled(self._program, bool(on))
            except OSError:
                self._state.notify("Windows did not allow to change what starts with it")
        self.changed.emit()
