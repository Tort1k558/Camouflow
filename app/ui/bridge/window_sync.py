"""Synchronizing open profiles, for QML."""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict, List

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.services.window_sync import WindowSync

LOGGER = logging.getLogger(__name__)


class SyncBridge(QObject):
    changed = pyqtSignal()
    _reported = pyqtSignal(object, str, str)
    _noted = pyqtSignal(object, str)
    _begun = pyqtSignal(object, str)
    _arranged = pyqtSignal(int)

    def __init__(self, profiles, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._profiles, self._app_state = profiles, app_state
        self._work: Any = None
        self._browsers: Dict[str, Any] = {}
        self._lead = self._note = ""
        self._busy = False
        self._problems: Dict[str, str] = {}
        self._reported.connect(self._on_report)
        self._noted.connect(self._on_note)
        self._begun.connect(self._on_begun)
        self._arranged.connect(self._on_arranged)
        self._timer = QTimer(self)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self._check)

    @pyqtProperty(bool, notify=changed)
    def active(self) -> bool:
        return self._work is not None

    @pyqtProperty(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(str, notify=changed)
    def lead(self) -> str:
        return self._lead

    @pyqtProperty(int, notify=changed)
    def followers(self) -> int:
        return max(0, len(self._browsers) - 1)

    @pyqtProperty(str, notify=changed)
    def note(self) -> str:
        return self._note

    @pyqtProperty("QVariantList", notify=changed)
    def problems(self) -> list:
        return [{"name": name, "text": text} for name, text in self._problems.items() if text]

    @pyqtProperty("QStringList", notify=changed)
    def members(self) -> List[str]:
        """The leading profile and those that repeat."""
        return [self._lead, *[name for name in self._browsers if name != self._lead]] if self._lead else []

    @pyqtSlot(result=str)
    def field(self) -> str:
        """The field that waits for different texts; asked when the window opens."""
        return self._work.field if self._work is not None and not self._busy else ""

    @pyqtSlot("QVariantList", result=bool)
    def typeEach(self, texts) -> bool:  # noqa: N802
        names, texts = self.members, [str(text) for text in texts]
        if self._work is None or len(texts) != len(names) or not self._work.each(texts[0], dict(zip(names[1:], texts[1:]))):
            self._say("Click the field in your window first")
            return False
        return True

    @pyqtSlot("QVariantList", result="QVariantList")
    def ready(self, names) -> List[str]:
        """Those of the profiles whose browsers are open."""
        live = self._profiles._live_browsers
        return [str(name) for name in names if str(name) in live and live[str(name)].ready]

    @pyqtSlot("QVariantList")
    def arrange(self, names) -> None:
        """The windows of these profiles side by side; the leading one of a synchronization is the first."""
        chosen = self.ready([str(name) for name in names] or list(self._browsers))
        live = self._profiles._live_browsers
        if self._lead in chosen:
            chosen = [self._lead, *[name for name in chosen if name != self._lead]]
        if len(chosen) < 2:
            self._say("Open at least two of the selected profiles first")
            return
        # Pages of CloakBrowser have a fixed size: in a smaller window a part of them would be out of reach.
        folders = {name: live[name].user_data_dir for name in chosen if getattr(live[name], "browser_engine", "") != "cloakbrowser"}
        if len(folders) < len(chosen):
            self._say("Windows of CloakBrowser stay as they are: their pages do not become smaller")
        if len(folders) < 2:
            return

        def work() -> None:
            from app.services import window_places
            try:
                moved = window_places.arrange(folders)
            except Exception:
                LOGGER.warning("The windows were not arranged", exc_info=True)
                moved = 0
            self._arranged.emit(moved)
        threading.Thread(target=work, daemon=True, name="window-places").start()

    def _on_arranged(self, moved: int) -> None:
        if not moved:
            self._say("The windows could not be arranged")

    @pyqtSlot(str, "QVariantList")
    def start(self, lead: str, names) -> None:
        if self._work is not None or self._busy or not self._profiles.canRun:
            return
        names = self.ready(list(dict.fromkeys([lead, *[str(name) for name in names]])))
        if lead not in names or len(names) < 2:
            self._say("Open at least two of the selected profiles first")
            return
        live = self._profiles._live_browsers
        self._browsers = {name: live[name] for name in names}
        self._lead, self._note, self._problems, self._busy = lead, "", {}, True
        followers = {name: browser for name, browser in self._browsers.items() if name != lead}
        work: Any = None
        work = WindowSync(self._browsers[lead], followers, lambda name, text: self._reported.emit(work, name, text), lambda text: self._noted.emit(work, text))
        self._work = work
        self.changed.emit()

        def begin() -> None:
            error = ""
            try:
                work.start()
            except Exception as problem:
                LOGGER.warning("Synchronizing did not start", exc_info=True)
                error = type(problem).__name__
            self._begun.emit(work, error)
        threading.Thread(target=begin, daemon=True, name="window-sync").start()

    @pyqtSlot()
    def stop(self) -> None:
        self._finish("Synchronizing stopped")

    def shutdown(self) -> None:
        self._timer.stop()
        work, self._work = self._work, None
        if work is not None:
            work.stop()

    def _finish(self, text: str) -> None:
        work, self._work = self._work, None
        if work is None:
            return
        self._timer.stop()
        work.active = False  # nothing more is passed on from this moment
        threading.Thread(target=work.stop, daemon=True, name="window-sync-stop").start()
        self._browsers, self._lead, self._note, self._problems, self._busy = {}, "", "", {}, False
        self.changed.emit()
        self._say(text)

    def _say(self, text: str) -> None:
        if self._app_state is not None:
            self._app_state.notify(text)

    def _on_begun(self, work: Any, error: str) -> None:
        if work is not self._work:
            if not error:  # stopped while it was starting
                threading.Thread(target=work.stop, daemon=True).start()
            return
        self._busy = False
        if error:
            self._finish("Synchronizing did not start. Try again")
            return
        self._timer.start()
        self.changed.emit()

    def _on_report(self, work: Any, name: str, text: str) -> None:
        if work is self._work and self._problems.get(name, "") != text:
            self._problems[name] = text
            self.changed.emit()

    def _on_note(self, work: Any, text: str) -> None:
        if work is self._work and self._note != text:
            self._note = text
            self.changed.emit()

    def _check(self) -> None:
        """Closed browsers leave; without the leading one or without followers there is nothing to do."""
        live = self._profiles._live_browsers
        gone = [name for name, browser in self._browsers.items() if live.get(name) is not browser]
        if not gone:
            return
        if self._lead in gone:
            self._finish("The leading profile was closed. Synchronizing stopped")
            return
        for name in gone:
            del self._browsers[name]
            self._problems.pop(name, None)
            self._work.followers.pop(name, None)
        if len(self._browsers) < 2:
            self._finish("Synchronizing stopped")
        else:
            self.changed.emit()
