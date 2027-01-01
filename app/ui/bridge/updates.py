"""Application updates for QML."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices, QGuiApplication

from app import updater
from app.storage.db import db_get_setting, db_set_settings
from app.version import APP_VERSION

LOGGER = logging.getLogger(__name__)
FIRST_CHECK = 6_000
NEXT_CHECK = 12 * 3600 * 1000
KEEP_PREVIOUS = 90_000


class UpdateBridge(QObject):
    changed = pyqtSignal()
    _checked = pyqtSignal(object, str, bool)
    _prepared = pyqtSignal(object, str)

    def __init__(self, busy=lambda: "", app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._busy, self._app_state = busy, app_state
        self._folder = updater.installation()
        self._release = None
        self._stage = ""
        self._percent = 0
        self._error = ""
        self._unreachable = False
        self._checking = False
        self._cancel = threading.Event()
        self._cleaning = None
        self._checked.connect(self._finish_check)
        self._prepared.connect(self._finish_prepare)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._automatic)
        if self._folder is not None:
            QTimer.singleShot(FIRST_CHECK, self._automatic)
            QTimer.singleShot(KEEP_PREVIOUS, self._clean_up)
            self._timer.start(NEXT_CHECK)

    @pyqtProperty(str, constant=True)
    def currentVersion(self) -> str:  # noqa: N802
        return APP_VERSION

    @pyqtProperty(bool, notify=changed)
    def available(self) -> bool:
        return self._release is not None

    @pyqtProperty(str, notify=changed)
    def version(self) -> str:
        return self._release.version if self._release else ""

    @pyqtProperty(str, notify=changed)
    def notes(self) -> str:
        """The list of changes without the technical part of the release text."""
        return self._release.notes.split("\nVerification:")[0].strip() if self._release else ""

    @pyqtProperty(str, notify=changed)
    def notesRu(self) -> str:  # noqa: N802
        return self._release.notes_ru if self._release else ""

    @pyqtProperty(str, notify=changed)
    def size(self) -> str:
        return f"{self._release.size / 2**20:.0f} MB" if self._release else ""

    @pyqtProperty(bool, constant=True)
    def canInstall(self) -> bool:  # noqa: N802
        return self._folder is not None

    @pyqtProperty(bool, notify=changed)
    def running(self) -> bool:
        return self._stage != ""

    @pyqtProperty(str, notify=changed)
    def stage(self) -> str:
        return self._stage

    @pyqtProperty(int, notify=changed)
    def percent(self) -> int:
        return self._percent

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty(bool, notify=changed)
    def checking(self) -> bool:
        return self._checking

    @pyqtProperty(bool, notify=changed)
    def automatic(self) -> bool:
        return str(db_get_setting("check_updates") or "true") != "false"

    @pyqtSlot(bool)
    def setAutomatic(self, enabled: bool) -> None:  # noqa: N802
        db_set_settings({"check_updates": "true" if enabled else "false"})
        self.changed.emit()

    def _automatic(self) -> None:
        if self.automatic and not self.running:
            self._check(False)

    def _clean_up(self) -> None:
        if not self.running:
            self._cleaning = threading.Thread(target=updater.clean_up, args=(self._folder,), daemon=True, name="update-cleanup")
            self._cleaning.start()

    @pyqtSlot()
    def check(self) -> None:
        self._check(True)

    def _check(self, asked: bool) -> None:
        if self._checking or self.running:
            return
        self._checking = True
        self.changed.emit()

        def work() -> None:
            release, error = None, ""
            try:
                release = updater.latest_release()
                if updater.version_key(release.version) > updater.version_key(APP_VERSION):
                    release = updater.with_skipped(release, APP_VERSION)
            except ValueError as exc:
                error = str(exc)
            except Exception as exc:
                LOGGER.exception("Checking for updates failed")
                error = f"Updates were not checked: {type(exc).__name__}"
            self._checked.emit(release, error, asked)
        threading.Thread(target=work, daemon=True, name="update-check").start()

    @pyqtSlot(object, str, bool)
    def _finish_check(self, release, error: str, asked: bool) -> None:
        self._checking = False
        if release is not None:
            newer = updater.version_key(release.version) > updater.version_key(APP_VERSION)
            self._release = release if newer else None
        if asked and self._app_state is not None:
            self._app_state.notify(error or (f"CamouFlow {release.version} is available" if self._release else "You have the latest version"))
        self.changed.emit()

    @pyqtSlot()
    def openPage(self) -> None:  # noqa: N802
        if self._release:
            QDesktopServices.openUrl(QUrl(self._release.page))

    @pyqtProperty(bool, notify=changed)
    def unreachable(self) -> bool:
        """This network does not give the package: it can come another way."""
        return self._unreachable and self._release is not None and self._folder is not None and not self.running

    @pyqtSlot()
    def openDownload(self) -> None:  # noqa: N802
        if self._release:
            QDesktopServices.openUrl(QUrl(self._release.url))

    @pyqtSlot(str)
    def installFrom(self, address: str) -> None:  # noqa: N802
        self._install(Path(QUrl(address).toLocalFile() or address))

    @pyqtSlot()
    def cancel(self) -> None:
        self._cancel.set()

    @pyqtSlot()
    def install(self) -> None:
        self._install()

    def _install(self, source: Path | None = None) -> None:
        if self.running or self._release is None or self._folder is None:
            return
        self._error = self._busy()
        if self._error:
            self.changed.emit()
            return
        self._cancel.clear()
        self._stage, self._percent = "Checking" if source else "Downloading", 0
        self.changed.emit()
        release = self._release

        def progress(done: int, total: int) -> None:
            percent = done * 100 // total
            if percent != self._percent:
                self._percent = percent
                self.changed.emit()

        def stage(text: str) -> None:
            self._stage = text
            self.changed.emit()

        def work() -> None:
            program, error = None, ""
            try:
                if self._cleaning is not None:
                    self._cleaning.join()  # it empties the folder that the new version is unpacked into
                program = updater.prepare(release, self._folder, APP_VERSION, progress, stage, self._cancel.is_set, source=source)
            except ValueError as exc:
                error = str(exc)
            except Exception as exc:
                LOGGER.exception("Preparing the update failed")
                error = f"The update was not prepared: {type(exc).__name__}"
            self._prepared.emit(program, error)
        threading.Thread(target=work, daemon=True, name="update-prepare").start()

    @pyqtSlot(object, str)
    def _finish_prepare(self, program, error: str) -> None:
        error = error or self._busy()
        if not error and not self._cancel.is_set():
            try:
                updater.hand_over(program, self._folder)
            except OSError as exc:
                error = f"The update was not started: {type(exc).__name__}"
            else:
                self._stage = "Restarting"
                self.changed.emit()
                QGuiApplication.quit()
                return
        self._stage, self._error = "", "" if self._cancel.is_set() else error
        self._unreachable = self._unreachable or self._error.startswith("The update was not downloaded")
        self.changed.emit()

    def shutdown(self) -> None:
        self._cancel.set()
