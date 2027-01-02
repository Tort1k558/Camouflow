"""Before a profile opens: has another profile been seen from the same address?

Sites link accounts that come from one address, and the history shows it only afterwards. The question comes while the
browser has not opened anything. Many profiles opened at once are not asked about, only marked.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, List

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.storage import db, profile_history
from app.storage.db import db_get_setting, db_set_setting

ENABLED, ALLOWED = "shared_ip_question", "shared_ip_allowed"
DAYS = 30
TEAM_SECONDS = 6  # the start does not wait longer for the server of the team
LOGGER = logging.getLogger(__name__)


def ago(seconds: float) -> str:
    hours = int(seconds // 3600)
    if hours < 1:
        return "less than an hour ago"
    if hours == 1:
        return "1 hour ago"
    return f"{hours} hours ago" if hours < 48 else f"{hours // 24} days ago"


class SharedIpBridge(QObject):
    changed = pyqtSignal()
    settingsWanted = pyqtSignal(str)
    _ask = pyqtSignal(object)
    _drop = pyqtSignal(object)
    _render = pyqtSignal(str)

    def __init__(self, state, profiles, parent=None):
        super().__init__(parent)
        self._state, self._profiles = state, profiles
        self._waiting: deque = deque()
        self._ask.connect(self._add)
        self._drop.connect(self._remove)
        self._render.connect(self._marked)

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return (db_get_setting(ENABLED) or "true") == "true"

    @pyqtSlot(bool)
    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        db_set_setting(ENABLED, "true" if enabled else "false")
        self.changed.emit()

    @pyqtProperty("QVariant", notify=changed)
    def question(self) -> Dict[str, Any]:
        return {key: self._waiting[0][key] for key in ("name", "exit", "others", "direct")} if self._waiting else {}

    @staticmethod
    def _allowed() -> List[str]:
        try:
            rows = json.loads(db_get_setting(ALLOWED) or "[]")
            return rows if isinstance(rows, list) else []
        except ValueError:
            return []

    def _folders(self, name: str) -> Dict[str, Any]:
        folders = {}
        for row in self._profiles._accounts_cache:
            other = str(row.get("name") or "")
            if other and other != name:
                try:
                    folders[other] = db.profile_storage_to_read(other, row.get("_storage_scope"))
                except (OSError, ValueError):
                    continue
        return folders

    @staticmethod
    def _find(ip: str, folders: Dict[str, Any]) -> List[Dict[str, str]]:
        now = time.time()
        return [{"name": name, "when": ago(now - last)} for name, last in profile_history.used_by_others(ip, folders, int(now - DAYS * 86400))]

    @staticmethod
    def _team(client: Any, profile_id: str, ip: str, mine: str) -> List[Dict[str, str]]:
        """What colleagues did on their computers. An older server does not know it, then there is nothing to say."""
        rows = []
        for row in client.exit_used_by(profile_id, ip):
            last = datetime.fromisoformat(str(row["last"]).replace("Z", "+00:00"))
            last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
            by = str(row.get("by") or "")
            name = str(row.get("name") or "") or "a profile that you do not see"
            rows.append({"name": f"{name} ({by})" if by and by.casefold() != mine.casefold() else name, "when": ago(time.time() - last.timestamp())})
        return rows

    def _tell(self, client: Any, profile_id: str, exit_seen: str) -> None:
        ip = profile_history.address(exit_seen)

        def work() -> None:
            try:
                client.tell_exit(profile_id, ip, exit_seen.partition(" · ")[0] if " · " in exit_seen else "")
            except Exception as error:
                LOGGER.info("The address was not told to the team: %s", type(error).__name__)
        if client and profile_id and ip:
            threading.Thread(target=work, daemon=True, name="tell-exit").start()

    def watch(self, name: str, browser: Any, stopped: threading.Event, many: bool, client: Any = None, profile_id: str = "") -> None:
        folders = self._folders(name)  # here, in the thread of the window
        direct = not getattr(browser, "_proxy_config", True)
        if direct:
            client = None  # the address of a person's own computer is compared here and told to nobody
        if client:
            def opened() -> None:
                service = getattr(browser, "_proxy_service", None)
                self._tell(client, profile_id, getattr(browser, "exit_changed_to", "") or (service.exit_seen() if service else ""))
            browser.add_ready_callback(opened)

        async def find(ip: str) -> List[Dict[str, str]]:
            others = await asyncio.to_thread(self._find, ip, folders)
            if client:
                try:
                    session = getattr(client, "session", None)
                    team = await asyncio.wait_for(asyncio.to_thread(self._team, client, profile_id, ip, str(getattr(session, "email", ""))), TEAM_SECONDS)
                    here = {row["name"] for row in others}
                    others += [row for row in team if row["name"].partition(" (")[0] not in here]
                except Exception as error:
                    LOGGER.info("The team was not asked about the address: %s", type(error).__name__)
            return others

        async def before(exit_seen: str) -> bool:
            answer = None
            while answer is None:  # a person may change the IP instead of answering: then the new one is looked at
                exit_seen = getattr(browser, "exit_changed_to", "") or exit_seen
                answer = await look(exit_seen)
            return answer

        async def look(exit_seen: str) -> bool | None:
            ip = profile_history.address(exit_seen)
            others = await find(ip) if ip else []
            browser.exit_shared_with = ""
            if not others:
                return True
            browser.exit_shared_with = ", ".join(row["name"] for row in others[:5])
            if many or not self.enabled or ip in self._allowed():
                self._render.emit(name if many and not direct else "")  # many without a proxy would all say the same
                return True
            asked = {"name": name, "exit": exit_seen, "ip": ip, "others": others[:6], "direct": direct, "answer": None}
            self._ask.emit(asked)
            while asked["answer"] is None:
                if stopped.is_set():
                    self._drop.emit(asked)
                    return False
                if (getattr(browser, "exit_changed_to", "") or exit_seen) != exit_seen:
                    self._drop.emit(asked)
                    return None
                await asyncio.sleep(0.1)
            return asked["answer"]
        browser.before_opening = before

    def moved(self, name: str, browser: Any, exit_seen: str) -> None:
        """The address has changed while the profile is open."""
        folders, ip = self._folders(name), profile_history.address(exit_seen)
        self._tell(self._profiles._live_server_clients.get(name), self._profiles._live_server_profile_ids.get(name, ""), exit_seen)

        def work() -> None:
            browser.exit_shared_with = ", ".join(row["name"] for row in self._find(ip, folders)[:5]) if ip else ""
            try:
                self._render.emit(name if browser.exit_shared_with else "")
            except RuntimeError:
                pass  # the program is gone
        threading.Thread(target=work, daemon=True, name="shared-ip").start()

    def _marked(self, name: str) -> None:
        self._profiles._render_accounts()
        shared = getattr(self._profiles._live_browsers.get(name), "exit_shared_with", "") if name else ""
        if shared:
            self._state.notify(f"{name} has the same IP as: {shared}")

    def _add(self, asked: Dict[str, Any]) -> None:
        self._waiting.append(asked)
        self.changed.emit()

    def _remove(self, asked: Dict[str, Any]) -> None:
        if asked in self._waiting:
            self._waiting.remove(asked)
            self.changed.emit()

    @pyqtSlot()
    def chooseProxy(self) -> None:  # noqa: N802
        """Do not open the profile; show its settings as soon as it is free, because an open one cannot be changed."""
        if not self._waiting:
            return
        name, tries = self._waiting[0]["name"], [100]
        self.answer(False, False)
        self._state.setPage("Profiles")
        timer = QTimer(self)

        def look() -> None:
            tries[0] -= 1
            free = name not in self._profiles._live_browsers
            if free or tries[0] <= 0:
                timer.stop()
                timer.deleteLater()
                if free:
                    self.settingsWanted.emit(name)
        timer.timeout.connect(look)
        timer.start(100)

    @pyqtSlot(bool, bool)
    def answer(self, opens: bool, remember: bool) -> None:
        if not self._waiting:
            return
        asked = self._waiting.popleft()
        if opens and (remember or asked["direct"]):  # without a proxy the answer will not change next time
            db_set_setting(ALLOWED, json.dumps([*[ip for ip in self._allowed() if ip != asked["ip"]], asked["ip"]][-500:]))
            for other in [row for row in self._waiting if row["ip"] == asked["ip"]]:
                self._waiting.remove(other)
                other["answer"] = True
        asked["answer"] = opens
        self.changed.emit()
