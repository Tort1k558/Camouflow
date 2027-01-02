"""Settings of the news in Telegram."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from app.services import telegram
from app.storage.db import db_get_setting, db_set_settings

LOGGER = logging.getLogger(__name__)
KEY, CHAT, NAME = "telegram_bot_key", "telegram_chat", "telegram_name"
WAIT_SECONDS, ASK_SECONDS = 180, 3


class TelegramBridge(QObject):
    changed = pyqtSignal()
    _finished = pyqtSignal(object, str)

    def __init__(self, state: Any, translate: Callable[[str], str] = str, parent: Any = None) -> None:
        super().__init__(parent)
        self._state, self._translate = state, translate
        self._busy, self._error = False, ""
        self._bot = self._key = ""  # a right key that waits for the first message
        self._stop = threading.Event()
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

    @pyqtProperty(str, notify=changed)
    def bot(self) -> str:
        """The bot that the person has to open now, or nothing."""
        return self._bot

    @pyqtSlot()
    def openBot(self) -> None:  # noqa: N802
        """Open the bot and wait: the first word in it finishes the connection."""
        if not self._bot or self._busy:
            return
        QDesktopServices.openUrl(QUrl(f"https://t.me/{self._bot}"))
        key, self._stop = self._key, threading.Event()
        self._work(lambda: self._join(key, self._stop))

    @pyqtSlot()
    def stopWaiting(self) -> None:  # noqa: N802
        self._stop.set()

    def _join(self, key: str, stop: Any = None) -> Callable[[], None]:
        until = time.monotonic() + (WAIT_SECONDS if stop is not None else 0)
        while True:
            try:
                chat, name = telegram.find_chat(key)
                break
            except telegram.NobodyWrote:
                if stop is not None and stop.wait(ASK_SECONDS):
                    return lambda: None  # given up by the person
                if stop is None or time.monotonic() >= until:
                    raise
        telegram.send(key, chat, self._translate("CamouFlow is connected. News of repeating tasks will come here."))

        def then() -> None:
            db_set_settings({KEY: key, CHAT: chat, NAME: name})
            self._bot = self._key = ""
        return then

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
            self._bot = self._key = ""
            key = telegram.key_of(text)
            bot = telegram.bot_name(key)
            try:
                return self._join(key)
            except telegram.NobodyWrote:
                if not bot:
                    raise

                def then() -> None:  # not a mistake: the next step is in Telegram
                    self._bot, self._key = bot, key
                return then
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
        self._stop.set()
        self._error = self._bot = self._key = ""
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
            LOGGER.warning("News did not reach Telegram: %s", last)
            self._finished.emit(None, last)
        threading.Thread(target=run, daemon=True, name="telegram-news").start()
