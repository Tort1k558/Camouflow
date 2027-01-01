"""Extensions page state for QML."""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot

from app.core import extensions

LOGGER = logging.getLogger(__name__)


class ExtensionsBridge(QObject):
    changed = pyqtSignal()
    added = pyqtSignal()
    _finished = pyqtSignal(str, str)

    def __init__(self, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._busy = False
        self._error = ""
        self._finished.connect(self._finish)
        extensions.clean_unused()
        self._items = extensions.items()

    @pyqtProperty("QVariantList", notify=changed)
    def items(self) -> list:
        return [{"id": item["id"], "name": item["name"], "version": item["version"], "description": item.get("description", ""),
                 "enabled": bool(item.get("enabled", True)), "changesProxy": extensions.guarded(item["id"]), "source": item.get("source", ""),
                 "browsers": ", ".join(extensions.ENGINE_NAMES[engine] for engine in item["engines"] if engine in extensions.ENGINE_NAMES)}
                for item in self._items]

    @pyqtProperty(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    def _run(self, work) -> None:
        if self._busy:
            return
        self._busy, self._error = True, ""
        self.changed.emit()

        def worker() -> None:
            name = error = ""
            try:
                name = work()["name"]
            except ValueError as exc:
                error = str(exc)
            except Exception as exc:
                LOGGER.exception("Adding an extension failed")
                error = f"The extension was not added: {type(exc).__name__}"
            self._finished.emit(name, error)
        threading.Thread(target=worker, daemon=True, name="extension-add").start()

    @pyqtSlot(str, str)
    def _finish(self, name: str, error: str) -> None:
        self._busy, self._error = False, error
        self._items = extensions.items()
        self.changed.emit()
        if not error:
            self.added.emit()
            if self._app_state is not None:
                self._app_state.notify(f"{name} will load when a profile is opened next time")

    @pyqtSlot(str)
    def addLink(self, link: str) -> None:  # noqa: N802
        self._run(lambda: extensions.add_from_store(link))

    @pyqtSlot(str)
    def addFile(self, url: str) -> None:  # noqa: N802
        path = QUrl(url).toLocalFile() if url.startswith("file:") else url
        self._run(lambda: extensions.add_from_file(path))

    def _change(self, work) -> None:
        try:
            work()
            self._error = ""
        except OSError as exc:
            self._error = f"The list was not saved: {exc.strerror or type(exc).__name__}"
        self._items = extensions.items()
        self.changed.emit()

    @pyqtSlot(str, bool)
    def setEnabled(self, identifier: str, enabled: bool) -> None:  # noqa: N802
        self._change(lambda: extensions.set_enabled(identifier, enabled))

    @pyqtSlot(str)
    def remove(self, identifier: str) -> None:
        self._change(lambda: extensions.remove(identifier))
