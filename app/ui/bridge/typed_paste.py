"""Ctrl+Shift+B in a browser of a profile types the clipboard as a person would.

The shortcut belongs to CamouFlow only while such a window is in front; other programs keep theirs.
"""

from __future__ import annotations

import ctypes
import os
import threading
from ctypes import wintypes

from PyQt6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication

from app.services import typed_paste
from app.storage.db import db_get_setting, db_set_setting

SETTING = "typed_paste"
HOTKEY_ID, WM_HOTKEY, NO_REPEAT = 0xCF01, 0x0312, 0x4000


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, pressed):
        super().__init__()
        self._pressed = pressed

    def nativeEventFilter(self, kind, message):  # noqa: N802
        event = wintypes.MSG.from_address(int(message))
        if event.message == WM_HOTKEY and event.wParam == HOTKEY_ID:
            self._pressed()
            return True, 0
        return False, 0


class TypedPasteBridge(QObject):
    changed = pyqtSignal()
    finished = pyqtSignal(str)

    def __init__(self, state, profiles, parent=None):
        super().__init__(parent)
        self._state, self._profiles = state, profiles
        self._desktop = typed_paste.supported()
        self._taken = self._refused = False
        self._typing: threading.Event | None = None
        self._known: tuple = (0, False)
        self.finished.connect(self._done)
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._look)
        if self._desktop:
            self._filter = _Filter(self.press)
            QCoreApplication.instance().installNativeEventFilter(self._filter)
            self._timer.start()

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return (db_get_setting(SETTING) or "true") == "true"

    @pyqtSlot(bool)
    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        db_set_setting(SETTING, "true" if enabled else "false")
        self.changed.emit()

    def _ours(self) -> bool:
        window = self._desktop.window()
        if window != self._known[0]:
            pid = self._desktop.owner(window)[1] if window else 0
            self._known = (window, bool(pid) and typed_paste.descends(pid, os.getpid(), typed_paste.parents()))
        return self._known[1]

    def _look(self) -> None:
        wanted = bool(self._profiles._live_browsers) and self.enabled and self._ours()
        if wanted == self._taken or wanted and self._refused:
            if not wanted:
                self._refused = False
            return
        if wanted:
            self._taken = bool(ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, NO_REPEAT | 2 | 4, ord("B")))
            self._refused = not self._taken  # another program has it; asked again after the next change of window
        else:
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
            self._taken = False

    def press(self) -> None:
        if self._typing:  # the second press stops it
            self._typing.set()
            return
        if not self._ours():
            return
        text = typed_paste.clean(QGuiApplication.clipboard().text())
        if not text:
            self._state.notify("The clipboard has no text to type")
            return
        if len(text) > typed_paste.LIMIT:
            self._state.notify(f"The text is too long to type: more than {typed_paste.LIMIT} characters")
            return
        caps = bool(self._desktop.user32.GetKeyState(typed_paste.CAPITAL) & 1)
        stop = self._typing = threading.Event()

        def work() -> None:
            told = ""
            try:
                if not typed_paste.type_text(text, self._desktop, caps, stop.is_set):
                    told = "Typing was stopped"
            except OSError as error:
                told = str(error)
            try:
                self.finished.emit(told)
            except RuntimeError:
                pass  # the program is gone
        threading.Thread(target=work, daemon=True, name="typed-paste").start()

    def _done(self, told: str) -> None:
        self._typing = None
        if told:
            self._state.notify(told)

    @pyqtSlot()
    def shutdown(self) -> None:
        self._timer.stop()
        if self._typing:
            self._typing.set()
        if self._taken:
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
            self._taken = False
