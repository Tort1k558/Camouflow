"""Buttons that ask the provider of a mobile proxy for a new IP."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.services import ip_change
from app.services.proxy_policy import account_proxy
from app.services.proxy_text import proxy_line


class IpChangeBridge(QObject):
    changed = pyqtSignal()
    finished = pyqtSignal(str, str)
    moved = pyqtSignal(str, str)

    def __init__(self, state, profiles, proxies, parent=None):
        super().__init__(parent)
        self._state, self._profiles, self._proxies = state, profiles, proxies
        self._revision = 0
        self._running: set[str] = set()
        self._closing = False
        self._links: dict[str, str] = {}  # every row of a long list asks, and the store is slow for that
        self.finished.connect(self._done)
        self.moved.connect(lambda name, address: profiles.exit_changed(lambda proxy: bool(proxy) and ip_change.key(proxy) == name, address))

    def _touch(self) -> None:
        self._links.clear()
        self._revision += 1
        self.changed.emit()

    @pyqtProperty(int, notify=changed)
    def revision(self) -> int:
        return self._revision

    @pyqtSlot(str, result=str)
    def linkFor(self, proxy: str) -> str:  # noqa: N802
        if proxy not in self._links:
            self._links[proxy] = ip_change.link_for(proxy)
        return self._links[proxy]

    @pyqtSlot(str, int, result=str)
    def shownProxy(self, pool: str, index: int) -> str:  # noqa: N802
        """The proxy of a row from the list that is already loaded: getProxy reads the session for every row."""
        entries = (self._proxies._pools_cache.get(pool) or {}).get("proxies") or []
        entry = entries[index] if 0 <= index < len(entries) else {}
        return str(entry.get("value") or "") if isinstance(entry, dict) else ""

    @pyqtSlot(str, result=bool)
    def isRunning(self, proxy: str) -> bool:  # noqa: N802
        return bool(self._running) and ip_change.key(proxy) in self._running

    @pyqtSlot(str, result=str)
    def proxyOf(self, profile: str) -> str:  # noqa: N802
        """The proxy of a profile, when it has a link."""
        proxy = account_proxy(self._profiles._cached_account(profile) or {})
        return proxy if proxy and self.linkFor(proxy) else ""

    @pyqtSlot(str, str, str, result=bool)
    def saveLink(self, before: str, proxy: str, link: str) -> bool:  # noqa: N802
        try:
            ip_change.save_link(proxy, link, before)
        except ValueError as error:
            self._state.notify(str(error))
            return False
        self._touch()
        return True

    @pyqtSlot(str, result=str)
    def takeLinks(self, text: str) -> str:  # noqa: N802
        """Remember the links written behind proxies and return the proxies alone."""
        lines = []
        for line in text.splitlines():
            proxy, link = ip_change.split_line(line)
            proxy = proxy_line(proxy) or proxy
            if link and ip_change.key(proxy):
                ip_change.save_link(proxy, link)
                lines.append(proxy)
            else:
                lines.append(line)
        self._touch()
        return "\n".join(lines)

    @pyqtSlot(str)
    def change(self, proxy: str) -> None:
        name = ip_change.key(proxy)
        if not name or name in self._running:
            return
        self._running.add(name)
        self._touch()
        self._state.notify("Changing the IP. It can take a minute or two")

        def work() -> None:
            try:
                found = ip_change.change(proxy, lambda: self._closing)
                self.moved.emit(name, " · ".join(str(part) for part in (found.get("country_code") or found.get("country"), found["ip"]) if part))
                place = ", ".join(str(found[part]) for part in ("city", "country") if found.get(part))
                text = f"New IP: {found['ip']} ({place})" if place else f"New IP: {found['ip']}"
            except RuntimeError as error:
                text = str(error)
            except Exception as error:
                text = f"The IP was not changed: {type(error).__name__}"
            try:
                self.finished.emit(name, text)
            except RuntimeError:
                pass  # the window is gone

        threading.Thread(target=work, daemon=True, name="ip-change").start()

    def _done(self, name: str, text: str) -> None:
        self._running.discard(name)
        self._touch()
        self._state.notify(text)

    @pyqtSlot()
    def shutdown(self) -> None:
        self._closing = True
