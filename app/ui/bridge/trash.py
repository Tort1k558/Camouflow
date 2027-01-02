"""Deleted profiles for QML."""

from __future__ import annotations

import logging
import threading
import time

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.services import profile_bulk, profile_trash
from app.services.server_client import server_enabled

LOGGER = logging.getLogger(__name__)


class TrashBridge(QObject):
    changed = pyqtSignal()

    def __init__(self, profiles, parent=None) -> None:
        super().__init__(parent)
        self._profiles = profiles
        self._items = []
        profiles.busyChanged.connect(self.refresh)
        QTimer.singleShot(20_000, self._expire)

    def _expire(self) -> None:
        def work() -> None:
            try:
                profile_trash.remove_expired()
            except Exception:
                LOGGER.exception("Expired deleted profiles were not removed")
        threading.Thread(target=work, daemon=True, name="trash-expiry").start()

    @pyqtProperty("QVariantList", notify=changed)
    def items(self):
        return self._items

    @pyqtProperty(bool, notify=changed)
    def local(self) -> bool:
        return not server_enabled()

    @pyqtSlot()
    def refresh(self) -> None:
        found = []
        for item in profile_trash.items():
            when = time.strftime("%d.%m.%Y %H:%M", time.localtime(item["deleted_at"]))
            found.append({**item, "detail": f"Files found without a profile on {when}" if item["leftover"] else f"Deleted {when}. Days until it is removed forever: {item['days_left']}"})
        if found != self._items:
            self._items = found
        self.changed.emit()

    @pyqtSlot(str)
    def restore(self, identifier: str) -> None:
        def work(client):
            name = profile_trash.restore(identifier)
            try:
                other = profile_bulk.take_back(name, self._profiles._parse_proxy_value)
            except Exception:  # the profile is back, and that is what was asked for
                LOGGER.warning("The proxy of a restored profile was not looked at", exc_info=True)
                other = ""
            return f"Profile {name} restored, but its proxy now belongs to {other}. Give one of them another proxy" if other else f"Profile {name} restored"
        if self._profiles._ensure_allowed("admin"):
            self._profiles._mutate(work)

    @pyqtSlot()
    def restoreAll(self) -> None:  # noqa: N802
        """After many were deleted at once by mistake. One that fails does not stop the others."""
        wanted = [item["id"] for item in profile_trash.items() if not item["leftover"]]

        def work(client):
            done, others, failed = 0, 0, []
            for identifier in wanted:
                try:
                    name = profile_trash.restore(identifier)
                except (OSError, ValueError) as error:
                    failed.append(str(error))
                    continue
                done += 1
                try:
                    others += bool(profile_bulk.take_back(name, self._profiles._parse_proxy_value))
                except Exception:
                    LOGGER.warning("The proxy of a restored profile was not looked at", exc_info=True)
            if failed:
                return f"Restored profiles: {done} of {len(wanted)}. Not restored: {failed[0]}"
            if others:
                return f"Restored profiles: {done}. Proxies that now belong to other profiles too: {others}"
            return f"Restored profiles: {done}"
        if wanted and self._profiles._ensure_allowed("admin"):
            self._profiles._mutate(work)

    @pyqtSlot(str)
    def remove(self, identifier: str) -> None:
        def work(client):
            profile_trash.remove(identifier)
            return "Removed forever"
        if self._profiles._ensure_allowed("admin"):
            self._profiles._mutate(work)
