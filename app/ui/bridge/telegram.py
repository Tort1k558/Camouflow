"""Settings of the news in Telegram."""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.services import telegram
from app.storage.db import db_get_setting, db_set_settings

LOGGER = logging.getLogger(__name__)
KEY, CHAT, NAME = "telegram_bot_key", "telegram_chat", "telegram_name"


class TelegramBridge(QObject):
    changed = pyqtSignal()
    _finished = pyqtSignal(object, str)

    def __init__(self, state: Any, translate: Callable[[str], str] = str, parent: Any = None) -> None:
        super().__init__(parent)
        self._state, self._translate = state, translate
        self._busy, self._error = False, ""
        self._finished.connect(self._done)

    @pyqtProperty(bool, notify=changed)
    def connected(self) -> bool:
        return bool(db_get_setting(KEY) and db_get_setting(CHAT))

    @pyqtProperty(str, notify=changed)
    def name(self) -> str:
        return str(db_get_setting(NAME) or "")

    @pyqtProperty(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    def _work(self, work: Callable[[], Any]) -> None:
        """work returns what to do in the window afterwards."""
        if self._busy:
            return
        self._busy, self._error = True, ""
        self.changed.emit()

        def run() -> None:
            then, error = None, ""
            try:
                then = work()
            except telegram.TelegramError as problem:
                error = str(problem)
            except Exception as problem:
                LOGGER.warning("Telegram: %s", type(problem).__name__)
                error = "Telegram refused the message"
            self._finished.emit(then, error)
        threading.Thread(target=run, daemon=True, name="telegram").start()

    @pyqtSlot(object, str)
    def _done(self, then: Any, error: str) -> None:
        self._busy, self._error = False, error
        if then is not None:
            then()
        self.changed.emit()

    @pyqtSlot(str)
    def connectBot(self, text: str) -> None:  # noqa: N802
        def work():
            key = telegram.key_of(text)
            chat, name = telegram.find_chat(key)
            telegram.send(key, chat, self._translate("CamouFlow is connected. News of repeating tasks will come here."))
            return lambda: db_set_settings({KEY: key, CHAT: chat, NAME: name})
        self._work(work)

    @pyqtSlot()
    def sendTest(self) -> None:  # noqa: N802
        key, chat = str(db_get_setting(KEY) or ""), str(db_get_setting(CHAT) or "")

        def work():
            telegram.send(key, chat, self._translate("A test message from CamouFlow"))
            return lambda: self._state.notify("Sent. Look into Telegram")
        self._work(work)

    @pyqtSlot()
    def disconnectBot(self) -> None:  # noqa: N802
        db_set_settings({KEY: "", CHAT: "", NAME: ""})
        self._error = ""
        self.changed.emit()

    def tell(self, title: str, text: str) -> None:
        """In the background and at most one more try: a price is news for minutes, not for a queue."""
        key, chat = str(db_get_setting(KEY) or ""), str(db_get_setting(CHAT) or "")
        if not key or not chat:
            return

        def run() -> None:
            for wait in (0, 30):
                if wait:
                    threading.Event().wait(wait)
                try:
                    telegram.send(key, chat, f"{title}\n{text}")
                    return
                except telegram.TelegramError as problem:
                    last = str(problem)
            self._finished.emit(None, last)
        threading.Thread(target=run, daemon=True, name="telegram-news").start()
