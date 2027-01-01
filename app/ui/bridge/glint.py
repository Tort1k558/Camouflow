"""Installation state of the Glint browser for QML."""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from app.core import engine_download, glint_install
from app.storage import db

LOGGER = logging.getLogger(__name__)
PRELOAD = "glint_preload"  # "off" after a person has cancelled it
AGAIN = 30 * 60 * 1000


def _paid_by_the_megabyte() -> bool:
    try:
        from PyQt6.QtNetwork import QNetworkInformation

        return bool(QNetworkInformation.loadDefaultBackend() and QNetworkInformation.instance().isMetered())
    except Exception:  # not known
        return False


class GlintBridge(QObject):
    changed = pyqtSignal()
    _finished = pyqtSignal(str)
    _reported = pyqtSignal()
    _preloaded = pyqtSignal(str)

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
        self._shared = {}  # a download that a profile or the start of the program has begun
        self._preloading = self._closing = False
        self._preload_cancel = threading.Event()
        self._preloaded.connect(self._after_preload)
        self._reported.connect(self._follow)
        engine_download.listen(self._reported.emit)

    def _follow(self) -> None:
        shared = engine_download.state("native")
        if shared != self._shared:
            self._shared = shared
            if not shared:
                self._installed = glint_install.installed()
            self.changed.emit()

    @staticmethod
    def _missing_or_old() -> bool:
        """Sites see the version of a browser, so an old Glint stands out: whoever has it gets the new one."""
        return glint_install.update_available() or (glint_install.installed() is None and db.db_get_browser_engine() == "native")

    def _wanted(self) -> bool:
        """In advance only where new profiles are made in Glint, and only for the installed program."""
        from app import updater

        asked = os.environ.get("CAMOUFLOW_GLINT_PRELOAD", "")
        if asked == "0" or not (asked == "1" or updater.installation()) or glint_install.RELEASE is None:
            return False
        return (not self._closing and not self._running and not self._preloading and self._missing_or_old()
                and (db.db_get_setting(PRELOAD) or "") != "off" and not _paid_by_the_megabyte())

    @pyqtSlot()
    def preload(self) -> None:
        """200 MB while the person looks around, so the first profile opens at once. A profile opened meanwhile shares the download."""
        if not self._wanted():
            return
        self._preloading = True
        self._preload_cancel.clear()
        settings = db.db_get_native_defaults()

        def work() -> None:
            error = ""
            try:
                if glint_install.update_available():
                    engine_download.update_glint(self._preload_cancel.is_set)
                else:
                    engine_download.prepare_glint(settings, self._preload_cancel.is_set)
            except glint_install.Cancelled:
                pass
            except Exception as problem:  # nobody has asked for it: the first profile will try again and tell
                error = str(problem) or type(problem).__name__
                LOGGER.warning("Glint was not downloaded in advance: %s", error)
            try:
                self._preloaded.emit(error)
            except RuntimeError:
                pass  # the window is gone
        threading.Thread(target=work, daemon=True, name="glint-preload").start()

    @pyqtSlot(str)
    def _after_preload(self, error: str) -> None:
        self._preloading = False
        self._installed = glint_install.installed()
        self.changed.emit()
        if error and not self._closing:
            QTimer.singleShot(AGAIN, self.preload)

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
        return self._running or bool(self._shared)

    @pyqtProperty(bool, notify=changed)
    def canCancel(self) -> bool:  # noqa: N802
        return self._running or self._preloading

    @pyqtProperty(int, notify=changed)
    def percent(self) -> int:
        return self._percent if self._running else int(self._shared.get("percent") or 0)

    @pyqtProperty(str, notify=changed)
    def stage(self) -> str:
        return self._stage if self._running else str(self._shared.get("stage") or "")

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty(bool, notify=changed)
    def unreachable(self) -> bool:
        """Whoever tried: the button, a profile that was opened, or the download in advance."""
        return glint_install.UNREACHABLE.is_set() and not self.running

    @pyqtSlot()
    def openDownload(self) -> None:  # noqa: N802
        """In the person's own browser: it may have a VPN, and the link can be opened on another computer."""
        if glint_install.RELEASE:
            QDesktopServices.openUrl(QUrl(glint_install.RELEASE.url))

    @pyqtSlot(str)
    def installFrom(self, address: str) -> None:  # noqa: N802
        self._install(Path(QUrl(address).toLocalFile() or address))

    @pyqtSlot()
    def install(self) -> None:
        self._install()

    def _install(self, source: Path | None = None) -> None:
        if self.running:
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
                glint_install.install(progress, stage, self._cancel.is_set, source=source)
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
        if self._preloading:
            self._preload_cancel.set()
            db.db_set_setting(PRELOAD, "off")

    @pyqtSlot(str)
    def _finish(self, error: str) -> None:
        self._running, self._error = False, error
        self._installed = glint_install.installed()
        self.changed.emit()
        if self._app_state is not None and not self._cancel.is_set():
            self._app_state.notify(error or f"Glint {self.version} is installed")

    def shutdown(self) -> None:
        self._closing = True
        glint_install.CLOSING.set()
        self._cancel.set()
        self._preload_cancel.set()
