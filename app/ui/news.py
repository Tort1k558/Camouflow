"""Tell through Windows that a repeating task has a new answer: the window of the program is usually behind others."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QSystemTrayIcon


class News(QObject):
    def __init__(self, language: Any, icon: Any, show_runs: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self._language, self._icon, self._show_runs = language, icon, show_runs
        self._tray: Any = None

    def tell(self, scenario: str, profile: str, answer: str) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        if self._tray is None:  # only for those who need it: an icon beside the clock appears with the first news
            self._tray = QSystemTrayIcon(self._icon(), self)
            self._tray.setToolTip("CamouFlow")
            self._tray.messageClicked.connect(self._show_runs)
            self._tray.activated.connect(lambda reason: self._show_runs())
        self._tray.show()
        self._tray.showMessage(self._language.scenario(scenario, ""), f"{profile}: {answer}", self._icon(), 10000)

    def close(self) -> None:
        if self._tray is not None:
            self._tray.hide()
