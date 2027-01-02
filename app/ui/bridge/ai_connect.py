"""The window "Connect AI": a provider, a key, a model, and nothing is saved until the model has answered."""

from __future__ import annotations

import asyncio
import threading

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from app.services.ai_agent.llm import LLMClient, LLMConfig, LLMError, base_address
from app.services.ai_agent.providers import PROVIDERS, explain, list_models
from app.storage import db


class AIConnectBridge(QObject):
    changed = pyqtSignal()
    connected = pyqtSignal()
    _answered = pyqtSignal(int, object, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._models: list = []
        self._error = ""
        self._busy = False
        self._turn = 0  # an answer to a question that was withdrawn is not shown
        self._answered.connect(self._accept)

    @pyqtProperty("QVariantList", constant=True)
    def providers(self) -> list:
        return [dict(row) for row in PROVIDERS]

    @pyqtProperty("QStringList", notify=changed)
    def models(self) -> list:
        return self._models

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @pyqtSlot()
    def clear(self) -> None:
        self._turn += 1
        self._models, self._error, self._busy = [], "", False
        self.changed.emit()

    @pyqtSlot(int)
    def openKeys(self, number: int) -> None:  # noqa: N802
        if 0 <= number < len(PROVIDERS) and PROVIDERS[number]["keys"]:
            QDesktopServices.openUrl(QUrl(PROVIDERS[number]["keys"]))

    def _ask(self, work) -> None:
        self._turn += 1
        turn, self._busy, self._error = self._turn, True, ""
        self.changed.emit()

        def run():
            try:
                found, error = work(), ""
            except LLMError as problem:
                found, error = None, explain(problem)
            except Exception as problem:  # noqa: BLE001 - the window must not wait for ever
                found, error = None, f"{type(problem).__name__}: {problem}"[:300]
            self._answered.emit(turn, found, error)

        threading.Thread(target=run, name="ai-connect", daemon=True).start()

    @staticmethod
    def _address(url: str) -> str:
        return base_address(url)

    @pyqtSlot(str, str)
    def findModels(self, url: str, key: str) -> None:  # noqa: N802
        url, key = self._address(url), key.strip()
        if not url.startswith(("http://", "https://")):
            self._error = "AI base URL must start with http:// or https://"
            self.changed.emit()
            return
        self._ask(lambda: list_models(url, key))

    @pyqtSlot(str, str, str)
    def connectTo(self, url: str, key: str, model: str) -> None:  # noqa: N802
        url, key, model = self._address(url), key.strip(), model.strip()

        def work():
            from app.services.ai_agent.loop import SYSTEM_PROMPT

            asyncio.run(LLMClient(LLMConfig(url, key, model)).next_action([
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Connection test. Reply with the done action and result 'connection ok'."},
            ]))
            return {"ai_enabled": "true", "ai_base_url": url, "ai_api_key": key, "ai_model": model}

        self._ask(work)

    @pyqtSlot(int, object, str)
    def _accept(self, turn: int, found, error: str) -> None:
        if turn != self._turn:
            return
        self._busy, self._error = False, error
        if isinstance(found, list):
            self._models = found
        elif isinstance(found, dict):
            try:
                db.db_set_settings(found)
            except Exception as problem:  # noqa: BLE001
                self._error = f"Cannot save settings: {problem}"
        self.changed.emit()
        if isinstance(found, dict) and not self._error:
            self.connected.emit()
