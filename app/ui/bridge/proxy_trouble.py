"""A profile did not open because its proxy does not work: what a person can do about it, in one window.

The reason used to flash at the bottom of the window. The person was left with a closed profile and had to find the
proxy, a free one and the place to change it.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.core.proxy_utils import proxy_display_address
from app.services import profile_bulk
from app.services.proxy_policy import account_proxy
from app.services.server_client import ServerClient, get_server_session

LOGGER = logging.getLogger(__name__)
FAILED = "Proxy verification failed: "


def free_in_team(rows: List[Dict[str, Any]], group: str, used: set) -> List[Dict[str, Any]]:
    """Proxies of this group that no profile has and that have not failed."""
    return [row for row in rows if str(row.get("group_name") or "Default") == group and not row.get("assigned_profile_id") and str(row.get("id") or "") not in used
            and str(row.get("status") or "") != "failed" and str((row.get("last_check") or {}).get("status") or "") != "fail"]


def replace_in_team(client: Any, name: str, group: str) -> Optional[str]:
    """Another proxy of the group for this profile. Returns the problem, or None when it has one."""
    profiles = client.profiles()
    profile = next((row for row in profiles if row.get("name") == name), None)
    if profile is None:
        return "Profile not found"
    old = str(profile.get("proxy_id") or "")
    used = {str(row.get("proxy_id") or "") for row in profiles}
    choice = next(iter(free_in_team(client.proxies(), group, used)), None)
    if choice is None:
        return f"{group} has no free working proxies"
    client.update_proxy(str(choice["id"]), {"assigned_profile_id": str(profile["id"])})
    try:
        client.update_profile(str(profile["id"]), {"proxy_id": str(choice["id"])})
    except Exception:
        client.update_proxy(str(choice["id"]), {"assigned_profile_id": ""})
        raise
    if old:
        client.update_proxy(old, {"assigned_profile_id": ""})
    return None


class ProxyTroubleBridge(QObject):
    changed = pyqtSignal()
    settingsWanted = pyqtSignal(str)
    _replaced = pyqtSignal(object, str, str)

    def __init__(self, state: Any, profiles: Any, proxies: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self._state, self._profiles, self._proxies = state, profiles, proxies
        self._question: Dict[str, Any] = {}
        self._replaced.connect(self._after_replacing)

    @pyqtProperty("QVariant", notify=changed)
    def question(self) -> Dict[str, Any]:
        return self._question

    def ask(self, name: str, error: str) -> bool:
        """Whether the window is shown. A second profile waits for nobody: its message is at the bottom, as before."""
        if not error.startswith(FAILED) or self._question:
            return False
        account = self._profiles._cached_account(name) or {}
        reason, group = error[len(FAILED):].strip() or "No connection", str(account.get("proxy_pool") or "")
        free, session = 0, get_server_session()
        if group and session.enabled:
            free = self._team(session, account, group, reason)
        elif group:
            try:
                self._mark(name, group, reason)
                free = profile_bulk.working(group, self._profiles._parse_proxy_value)
            except Exception as problem:
                LOGGER.warning("The proxy group of a profile cannot be read: %s", type(problem).__name__)
        self._question = {"name": name, "reason": reason, "address": proxy_display_address(account_proxy(account)), "group": group, "free": free}
        self.changed.emit()
        return True

    def _team(self, session: Any, account: Dict[str, Any], group: str, reason: str) -> int:
        """How many the list on the screen has; the colleagues learn that this one does not work."""
        proxy = account.get("_server_proxy") or {}
        identity, value = str(proxy.get("id") or ""), str(proxy.get("value") or "")

        def tell() -> None:
            try:
                ServerClient(session).check_proxy(identity, {"value": value, "ok": False, "ms": 0, "error": reason[:200], "country": "", "ip": ""})
            except Exception as problem:
                LOGGER.warning("The team was not told about a proxy that does not work: %s", type(problem).__name__)
        if identity:
            threading.Thread(target=tell, daemon=True, name="proxy-trouble-tell").start()
        entries = (self._proxies._pools_cache.get(group) or {}).get("proxies", [])
        rows = [{"id": row.get("id"), "group_name": group, "assigned_profile_id": row.get("assigned_to"), "last_check": row.get("last_check"),
                 "status": (row.get("last_check") or {}).get("status")} for row in entries if isinstance(row, dict)]
        return len(free_in_team(rows, group, {identity}))

    def _after_replacing(self, session: Any, name: str, problem: str) -> None:
        if session != get_server_session():
            return
        if problem:
            self._state.notify(problem)
            return
        self._profiles.refresh()
        self._proxies.refresh()
        self._profiles.startProfile(name)

    def _mark(self, name: str, group: str, reason: str) -> None:
        """The list of proxies shows it, too, and nobody gets this one while others are free."""
        for value in profile_bulk.values_of(name, group):
            self._proxies._store_local_check(group, value, {"status": "fail", "error": reason, "mode": "internet"})
        self._proxies.refresh()

    def _take(self) -> Dict[str, Any]:
        question, self._question = self._question, {}
        self.changed.emit()
        return question

    @pyqtSlot()
    def close(self) -> None:
        if self._question:
            self._take()

    @pyqtSlot()
    def again(self) -> None:
        name = self._take().get("name")
        if name:
            self._profiles.startProfile(name)

    @pyqtSlot()
    def another(self) -> None:
        """A free one from the same group, and open."""
        question = self._take()
        name, group = question.get("name"), question.get("group")
        if not name or not group or not self._profiles._ensure_allowed("manager"):
            return
        session = get_server_session()
        if session.enabled:
            def work() -> None:
                try:
                    problem = replace_in_team(ServerClient(session), name, group) or ""
                except Exception as error:
                    problem = str(error) or type(error).__name__
                try:
                    self._replaced.emit(session, name, problem)
                except RuntimeError:
                    pass  # the program is gone
            threading.Thread(target=work, daemon=True, name="proxy-trouble-replace").start()
            return
        try:
            profile_bulk.set_proxies([name], group, self._profiles._parse_proxy_value, another=True)
        except ValueError as problem:
            self._state.notify(str(problem))
            return
        self._profiles.refresh()
        self._proxies.refresh()
        self._profiles.startProfile(name)

    @pyqtSlot()
    def settings(self) -> None:
        name = self._take().get("name")
        if name:
            self._state.setPage("Profiles")
            self.settingsWanted.emit(name)
