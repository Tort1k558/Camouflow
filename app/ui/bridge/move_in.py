"""The window "Move from another browser"."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Dict, List

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot

from app.core import waiting_cookies
from app.services import ip_change, move_in, profile_trash
from app.services.proxy_policy import account_proxy
from app.services.server_client import server_enabled
from app.storage import db
from app.ui.bridge.models import DictListModel


class MoveBridge(QObject):
    changed = pyqtSignal()
    done = pyqtSignal()
    asked = pyqtSignal()
    _read = pyqtSignal(int, object, str)

    def __init__(self, profiles, parent=None) -> None:
        super().__init__(parent)
        self._profiles = profiles
        self._rows: List[Dict[str, Any]] = []
        self._model = DictListModel(["name", "file", "count", "sites", "problem", "exists", "proxy", "tag"], parent=self)
        self._error = ""
        self._reading = 0
        self._request = 0
        self._wanted = False
        self._read.connect(self._finish_read)

    @pyqtProperty(QObject, constant=True)
    def model(self) -> QObject:
        return self._model

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty(bool, notify=changed)
    def reading(self) -> bool:
        return bool(self._reading)

    @pyqtProperty(int, notify=changed)
    def ready(self) -> int:
        return sum(not row["problem"] for row in self._rows)

    @pyqtSlot()
    def ask(self) -> None:
        """Somebody chose moving on another page; the page of profiles has the window and may not be there yet."""
        self._wanted = True
        self.asked.emit()

    @pyqtSlot(result=bool)
    def take(self) -> bool:
        wanted, self._wanted = self._wanted, False
        return wanted

    @pyqtSlot()
    def clear(self) -> None:
        self._request += 1
        self._reading = 0
        self._show([], "")

    @pyqtSlot()
    def forgetError(self) -> None:  # noqa: N802
        if self._error:
            self._error = ""
            self.changed.emit()

    def _show(self, rows: List[Dict[str, Any]], error: str) -> None:
        self._rows, self._error = rows, error
        self._model.set_rows({**row, "tag": row.get("tag") or "", "count": len(row["cookies"]), "proxy": re.sub(r"^.*@|^\w+://|\[http.*$", "", row.get("proxy") or "")} for row in rows)
        self.changed.emit()

    @pyqtSlot("QVariantList")
    def open(self, addresses) -> None:
        paths = [Path(url.toLocalFile() if isinstance(url, QUrl) else QUrl(str(url)).toLocalFile() or str(url)) for url in addresses]
        self._request += 1
        request, self._reading = self._request, 1
        in_team = [str(row.get("name") or "") for row in self._profiles._accounts_cache] if server_enabled() else None
        self.changed.emit()

        def work() -> None:
            rows, error = [], ""
            try:
                rows = move_in.read(paths, self._profiles._cookie_draft, [str(row.get("name") or "") for row in db.db_get_accounts()] if in_team is None else in_team,
                                    lambda text: bool(self._profiles._parse_proxy_value(text)))
            except (OSError, ValueError) as problem:
                error = str(problem)
            self._read.emit(request, rows, error)
        threading.Thread(target=work, daemon=True, name="move-in-read").start()

    def _finish_read(self, request: int, rows: List[Dict[str, Any]], error: str) -> None:
        if request == self._request:
            self._reading = 0
            self._show(rows, error)

    @pyqtSlot(str, str)
    def start(self, engine: str, proxies: str) -> None:
        """Create the profiles and leave their cookies; nothing is created when something is wrong."""
        rows = [row for row in self._rows if not row["problem"]]
        if not rows or not self._profiles._ensure_allowed("manager"):
            return
        try:
            given = move_in.with_proxies(self._rows, proxies, self._profiles._parse_proxy_value)
        except ValueError as problem:
            self._error = str(problem)
            self.changed.emit()
            return

        def work(client):
            # Links that change the address of a mobile proxy; they stay on this computer.
            ip_change.save_links({row["proxy"]: row["link"] for row in rows if row.get("link") and ip_change.is_link(row["link"])})
            if client:
                place = lambda profile: db.cloud_profile_scope(client.session.url, client.session.team_id, profile["id"])  # noqa: E731
                addresses = {name: account_proxy(proxy) for name, proxy in given.items()}
                move_in.to_team(client, rows, addresses, engine, lambda profile, cookies: waiting_cookies.leave(db.checked_profile_storage(profile["name"], place(profile)), cookies))
                self.done.emit()
                return f"Moved {len(rows)} profiles to the team. Open and close each of them once to share its sign-in"
            with db._STORAGE_LOCK:
                present = {str(row.get("name") or "").casefold() for row in db.db_get_accounts()}
                for row in rows:
                    if row["name"].casefold() not in present:
                        profile_trash.make_room(row["name"])
                accounts = db.db_get_accounts()
            # Thousands of files, so without the lock: the window needs it. A profile never appears before its cookies.
            for row in rows:
                if row["cookies"]:
                    waiting_cookies.leave(db.checked_profile_dir_for_email(row["name"], accounts=accounts), row["cookies"])
            with db._STORAGE_LOCK:
                present = {str(row.get("name") or "").casefold() for row in db.db_get_accounts()}
                db.db_add_accounts([{"name": row["name"], "stage": row.get("tag", ""), "_browser_engine": engine, **({"_notes": row["note"]} if row.get("note") else {}), **given.get(row["name"], {})} for row in rows if row["name"].casefold() not in present])
                known = {row["name"]: given[row["name"]] for row in rows if row["name"].casefold() in present and row["name"] in given}
                if known:
                    db.db_change_accounts(known)
            self.done.emit()
            return f"Moved {len(rows)} profiles. Their cookies will be there at the first opening"
        self._profiles._mutate(work)
