"""The switch "Do not let the computer sleep while tasks repeat"."""

from __future__ import annotations

import logging
from typing import Any

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app import keep_awake
from app.storage.db import db_get_setting, db_set_setting

LOGGER = logging.getLogger(__name__)
SETTING = "keep_awake"


class AwakeBridge(QObject):
    """Lives in the thread of the window: Windows keeps the request for this thread."""
    changed = pyqtSignal()

    def __init__(self, operations: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self._operations, self.held = operations, False
        self._enabled = str(db_get_setting(SETTING) or "") == "1"
        operations.changed.connect(self.refresh)
        self.refresh()

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return self._enabled

    @pyqtSlot(bool)
    def setEnabled(self, on: bool) -> None:  # noqa: N802
        self._enabled = bool(on)
        db_set_setting(SETTING, "1" if on else "")
        self.refresh()
        self.changed.emit()

    @pyqtSlot()
    def refresh(self) -> None:
        wanted = self._enabled and bool(self._operations.repeating.rows)
        if wanted != self.held:
            if not keep_awake.ask(wanted):
                LOGGER.warning("Windows did not take the request about sleep")
            self.held = wanted
