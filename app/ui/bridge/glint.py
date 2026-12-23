"""Installation state of the Glint browser for QML."""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.core import glint_install

LOGGER = logging.getLogger(__name__)


class GlintBridge(QObject):
    changed = pyqtSignal()
    _finished = pyqtSignal(str)

    def __init__(self, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._installed = glint_install.installed()
        self._running = False
        self._percent = 0
        self._stage = ""
        self._error = ""
        self._cancel = threading.Event()
        self._finished.connect(self._finish)

    @pyqtProperty(bool, notify=changed)
    def installed(self) -> bool:
        return self._installed is not None

    @pyqtProperty(str, notify=changed)
    def version(self) -> str:
        return self._installed["version"] if self._installed else ""

    @pyqtProperty(bool, notify=changed)
    def available(self) -> bool:
        return glint_install.RELEASE is not None

    @pyqtProperty(str, notify=changed)
    def availableVersion(self) -> str:  # noqa: N802
        return glint_install.RELEASE.version if glint_install.RELEASE else ""

    @pyqtProperty(str, notify=changed)
    def downloadSize(self) -> str:  # noqa: N802
        return f"{glint_install.RELEASE.size / 2**20:.0f} MB" if glint_install.RELEASE else ""

    @pyqtProperty(bool, notify=changed)
    def updateAvailable(self) -> bool:  # noqa: N802
        return bool(self._installed and glint_install.RELEASE and self._installed["sha256"] != glint_install.RELEASE.sha256)

    @pyqtProperty(bool, notify=changed)
    def running(self) -> bool:
        return self._running

    @pyqtProperty(int, notify=changed)
    def percent(self) -> int:
        return self._percent

    @pyqtProperty(str, notify=changed)
    def stage(self) -> str:
        return self._stage

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtSlot()
    def install(self) -> None:
        if self._running:
            return
        self._cancel.clear()
        self._running, self._percent, self._stage, self._error = True, 0, "Downloading", ""
        self.changed.emit()

        def progress(done: int, total: int) -> None:
            percent = int(done * 100 / total) if total else 0
            if percent != self._percent:
                self._percent = percent
                self.changed.emit()

        def stage(text: str) -> None:
            self._stage = text
            self.changed.emit()

        def work() -> None:
            error = ""
            try:
                glint_install.install(progress, stage, self._cancel.is_set)
            except glint_install.Cancelled:
                error = ""
            except (ValueError, OSError) as exc:
                error = str(exc)
            except Exception as exc:
                LOGGER.exception("Glint installation failed")
                error = f"Installation failed: {type(exc).__name__}"
            self._finished.emit(error)
        threading.Thread(target=work, daemon=True, name="glint-install").start()

    @pyqtSlot()
    def cancel(self) -> None:
        self._cancel.set()

    @pyqtSlot(str)
    def _finish(self, error: str) -> None:
        self._running, self._error = False, error
        self._installed = glint_install.installed()
        self.changed.emit()
        if self._app_state is not None and not self._cancel.is_set():
            self._app_state.notify(error or f"Glint {self.version} is installed")

    def shutdown(self) -> None:
        self._cancel.set()
