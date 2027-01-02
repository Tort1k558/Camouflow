"""Profiles bridge for QML."""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import logging
import math
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.core import waiting_cookies
from app.core.free_memory import room_for_browser
from app.core import engine_download, extensions
from app.services import account_lines, profile_bulk, profile_cache, profile_trash
from app.core.browser_interface import BrowserInterface
from app.services.proxy_policy import account_proxy, is_proxy_quarantined
from app.services.proxy_text import proxy_fields
from app.services.server_client import (
    ServerClient,
    ServerClientError,
    get_server_session,
    server_enabled,
)
from app.storage.db import (
    BROWSER_ENGINES,
    browser_settings_key,
    checked_profile_dir_for_email,
    checked_profile_storage,
    cloud_profile_scope,
    db_add_account,
    db_get_accounts,
    db_get_browser_engine,
    db_get_native_defaults,
    db_get_setting,
    db_set_setting,
    db_update_account,
)
from app.ui.bridge.background import BackgroundRead
from app.ui.bridge.cloud_permissions import allows, deny_message
from app.ui.bridge.models import DictListModel
from app.core import start_pages
from app.ui.first_tab_words import first_tab_words
from app.storage import profile_history
from app.storage.db import DATA_ROOT
from app.ui.bridge.settings import common_bookmarks, common_start_pages, restore_tabs_enabled
from app.ui.profile_resources import resource_presentation
from app.utils.parsing import DEFAULT_ACCOUNT_TEMPLATE, parse_account_line

LOGGER = logging.getLogger(__name__)
LOCK_TTL_MINUTES = 3
LOCK_HEARTBEAT_MS = 45_000


# States of team profiles: text and the colour of its dot. The same list is in the console.
LABELS = {"new": ("New", "calm"), "warming": ("Warming up", "busy"), "ready": ("Ready", "good"), "check": ("Needs a check", "warn"), "blocked": ("Blocked", "bad")}


UNREADABLE_PROXY = "proxy-not-recognized.invalid"


def exit_of(browser) -> str:
    """The address that sites see now. A changed IP of a mobile proxy replaces the one from the start."""
    changed = getattr(browser, "exit_changed_to", "")
    service = getattr(browser, "_proxy_service", None)
    return changed or (service.exit_seen() if hasattr(service, "exit_seen") else "")


def by_number(text: Any) -> List[Any]:
    """For sorting names: Shop 2 comes before Shop 10. Numbers and words always take turns, so they are never compared."""
    return [int(part) if number % 2 else part for number, part in enumerate(re.split(r"([0-9]+)", str(text or "").casefold()))]


MANY_DIRECT = "many_without_proxy_allowed"
CARD_NOTE_DELAY = 6000  # after the messages about the opening itself
LITTLE_SPACE = 2**30  # a browser with a few sites writes tens of megabytes


MOVE_HINT = "glint_move_hint"


class ProfilesBridge(QObject):
    busyChanged = pyqtSignal()
    profileSaved = pyqtSignal(str)
    profilesImportFinished = pyqtSignal(str)
    cookiesLoaded = pyqtSignal(str, str, str)
    proxyChecked = pyqtSignal(str, "QVariant")
    profilesCreated = pyqtSignal(str)
    profileMade = pyqtSignal(str)  # one, by the button: its settings open at once
    _video_card = None  # asked once
    modelChanged = pyqtSignal()
    countsChanged = pyqtSignal()
    message = pyqtSignal(str)
    browserResourceUpdated = pyqtSignal(str, object)
    uiCall = pyqtSignal(object)

    def __init__(self, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._model = DictListModel([
            "name", "note", "label", "labelTone", "id", "browser", "proxy", "exit", "exitShared", "health", "healthTooltip", "lastActive", "status", "stage", "tags", "running", "lockedBy", "lockExpires", "startAllowed", "stopAllowed", "editAllowed", "deleteAllowed", "unlockAllowed"
        ], parent=self)
        self._selection_model = DictListModel(["name"], parent=self)
        self._stages_model = DictListModel(["name", "count", "selected"], parent=self)
        self._selected_stage = ""
        self._search_query = ""
        self._profile_rows: List[Dict[str, Any]] = []
        self._busy = False
        self._accounts_index = {}
        self._accounts_cache = []
        self._just_made = ""
        self._accounts_session = None
        self._refresh_task = BackgroundRead(self, self._accept_accounts, self._emit_message)
        self._refresh_task.busyChanged.connect(self.modelChanged.emit)
        self._live_browsers: Dict[str, BrowserInterface] = {}
        self._browser_resources: Dict[str, Dict[str, Any]] = {}
        self._live_server_profile_ids: Dict[str, str] = {}
        self._live_server_clients = {}
        self._live_team_sessions = {}
        # Profiles being opened by the local API, with whether to hide the window.
        self.automation_requests: Dict[str, bool] = {}
        self._pending_starts = {}
        self._start_waiting: List[str] = []  # selected together; opened a few at a time
        self._many_names: set[str] = set()
        self._start_total = 0
        self._start_timer = QTimer(self)
        self._start_timer.setInterval(400)
        self._start_timer.timeout.connect(self._start_next)
        self._browser_stops = {}
        self._browser_threads = {}
        self._cookie_request_id = 0
        self._heartbeat_in_flight = False
        self._app_state = app_state
        self._last_counts = None
        self._resource_render_timer = QTimer(self)
        self._resource_render_timer.setSingleShot(True)
        self._resource_render_timer.setInterval(250)
        self._resource_render_timer.timeout.connect(self._render_accounts)
        self._lock_refresh_timer = QTimer(self)
        self._lock_refresh_timer.setInterval(30_000)
        self._lock_refresh_timer.timeout.connect(self.refresh)
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(LOCK_HEARTBEAT_MS)
        self._heartbeat_timer.timeout.connect(self._heartbeat_server_profiles)
        self.browserResourceUpdated.connect(self._on_browser_resource_updated)
        self.uiCall.connect(self._invoke_ui)
        self.busyChanged.connect(self._render_accounts)
        if app_state is not None:
            app_state.refreshRequested.connect(self.refresh)
            app_state.cloudChanged.connect(self.refresh)
            app_state.currentPageChanged.connect(self._on_page_changed)
        self.refresh()

    def _on_page_changed(self):
        if self._app_state.currentPage == "Profiles":
            self.refresh()

    @pyqtSlot(object)
    def _invoke_ui(self, callback) -> None:
        callback()

    @pyqtProperty(bool, notify=modelChanged)
    def loading(self):
        return self._refresh_task.busy

    @pyqtProperty(QObject, constant=True)
    def selectionModel(self):
        return self._selection_model

    @pyqtProperty(QObject, constant=True)
    def model(self) -> QObject:
        return self._model

    @pyqtProperty(QObject, constant=True)
    def stagesModel(self) -> QObject:  # noqa: N802
        return self._stages_model

    @pyqtProperty(str, notify=modelChanged)
    def selectedStage(self) -> str:  # noqa: N802
        return self._selected_stage

    @pyqtProperty(int, notify=countsChanged)
    def total(self) -> int:
        return self._model.rowCount()

    @pyqtProperty(int, notify=countsChanged)
    def running(self) -> int:
        return len(self._live_browsers)

    @pyqtProperty(bool, notify=modelChanged)
    def canRun(self) -> bool:  # noqa: N802
        return allows(self._app_state, "operator")

    @pyqtProperty(bool, constant=True)
    def hasVideoCard(self) -> bool:  # noqa: N802
        from app.core.video_card import has_video_card

        return has_video_card()

    @pyqtProperty(bool, notify=modelChanged)
    def canManage(self) -> bool:  # noqa: N802
        return allows(self._app_state, "manager")

    @pyqtProperty(bool, notify=modelChanged)
    def canEditCookies(self) -> bool:  # noqa: N802
        return not server_enabled() and self.canManage

    @pyqtProperty(bool, notify=modelChanged)
    def canAdmin(self) -> bool:  # noqa: N802
        return allows(self._app_state, "admin")

    def _ensure_allowed(self, min_role: str) -> bool:
        if allows(self._app_state, min_role):
            return True
        self._emit_message(deny_message(min_role))
        return False

    def live_browsers(self) -> Dict[str, BrowserInterface]:
        return self._live_browsers

    def _emit_message(self, text: str) -> None:
        if QThread.currentThread() != self.thread():
            self.uiCall.emit(lambda: self._emit_message(text))
            return
        self.message.emit(text)
        if self._app_state is not None:
            self._app_state.notify(text)

    def _server_client(self) -> Optional[ServerClient]:
        client = ServerClient()
        return client if client.configured else None

    def _server_accounts(self, client=None) -> List[Dict[str, Any]]:
        client = client or self._server_client()
        if not client:
            return []
        proxies = {str(item.get("id") or ""): item for item in client.proxies()}
        accounts: List[Dict[str, Any]] = []
        for profile in client.profiles():
            settings = profile.get("settings") if isinstance(profile.get("settings"), dict) else {}
            acc: Dict[str, Any] = {
                "id": str(profile.get("id") or ""),
                "name": str(profile.get("name") or ""),
                "stage": str(profile.get("group_name") or ""),
                "_browser_engine": str(profile.get("browser_engine") or "camoufox"),
                "_notes": str(profile.get("note") or ""),
                "_label": str(profile.get("label") or ""),
                "status": str(profile.get("status") or "idle"),
                "lock_user_id": str(profile.get("lock_user_id") or ""),
                "lock_user_email": str(profile.get("lock_user_email") or ""),
                "lock_user_name": str(profile.get("lock_user_name") or ""),
                "lock_expires_at": str(profile.get("lock_expires_at") or ""),
                "camoufox_settings": settings,
                "cloakbrowser_settings": settings,
                "native_settings": settings,
                "extra_fields": settings.get("variables") if isinstance(settings.get("variables"), dict) else {},
                "_server_profile": profile,
                "_storage_scope": cloud_profile_scope(client.session.url, client.session.team_id, profile["id"]),
            }
            proxy = proxies.get(str(profile.get("proxy_id") or ""))
            if proxy:
                acc.update(self._parse_proxy_value(str(proxy.get("value") or "")))
                acc["proxy_pool"] = str(proxy.get("group_name") or "")
                acc["_server_proxy"] = proxy
            if profile.get("proxy_id") and not account_proxy(acc):
                # Without this the profile would open directly and show the real address. This name never resolves.
                acc.update({"proxy_scheme": "socks5", "proxy_host": UNREADABLE_PROXY, "proxy_port": 1, "proxy_user": "", "proxy_password": ""})
            accounts.append(acc)
        return accounts

    def _server_account(self, name: str) -> Optional[Dict[str, Any]]:
        if QThread.currentThread() == self.thread():
            return self._cached_account(str(name or "").strip())
        target = str(name or "").strip()
        return next((acc for acc in self._server_accounts() if str(acc.get("name") or "") == target), None)

    def _server_proxy_id_from_fields(
        self,
        client: ServerClient,
        *,
        stage: str,
        proxy_host: str,
        proxy_port: str,
        proxy_user: str,
        proxy_password: str,
    ) -> Optional[str]:
        host = str(proxy_host or "").strip()
        port = str(proxy_port or "").strip()
        if not host or not port:
            return None
        user = str(proxy_user or "").strip()
        password = str(proxy_password or "").strip()
        value = account_proxy({"proxy_host": host, "proxy_port": port,
                               "proxy_user": user, "proxy_password": password})
        group_name = str(stage or "").strip() or "Default"
        for proxy in client.proxies():
            if str(proxy.get("value") or "") == value:
                return str(proxy.get("id") or "")
        created = client.create_proxy({"value": value, "group_name": group_name})
        return str(created.get("id") or "") or None

    def exit_changed(self, same_proxy, address: str) -> None:
        moved = [(name, browser) for name, browser in list(self._live_browsers.items()) if same_proxy(self._proxy_for(self._cached_account(name) or {}))]
        for name, browser in moved:
            browser.exit_changed_to = address
            if getattr(browser, "_opened_at", None) is not None:  # sites have not seen a profile that is only about to open
                profile_history.write(browser.profile_root, "exit", exit=address)
        for name, browser in moved:  # when all have written, so that they find each other
            if getattr(self, "shared_ip", None) and getattr(browser, "_opened_at", None) is not None:
                self.shared_ip.moved(name, browser, address)
        self._render_accounts()

    def _proxy_label(self, acc: Dict[str, Any]) -> str:
        host = str(acc.get("proxy_host") or "")
        port = acc.get("proxy_port")
        if host and port:
            return f"{host}:{port}"
        return str(acc.get("proxy_pool") or "None")

    @staticmethod
    def _settings_dict(value: Any) -> Optional[Dict[str, Any]]:
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
        return None

    @staticmethod
    def _parse_proxy_value(value: str) -> Dict[str, Any]:
        return proxy_fields(value)

    def _take_proxy_from_pool(self, pool_name: str, profile_name: str) -> Dict[str, Any]:
        pool_name = str(pool_name or "").strip()
        if not pool_name:
            return {}
        try:
            pools = json.loads(db_get_setting("proxy_pools") or "{}")
        except Exception:
            pools = {}
        pool = pools.get(pool_name) if isinstance(pools, dict) else None
        proxies = pool.get("proxies", []) if isinstance(pool, dict) else []
        used = profile_bulk.used_proxies()
        for entry in proxies:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("assigned_to") or "").strip():
                continue
            if is_proxy_quarantined(entry):
                continue
            details = self._parse_proxy_value(str(entry.get("value") or ""))
            if not details or profile_bulk.identity(details) in used:
                continue
            entry["assigned_to"] = profile_name
            db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
            details["proxy_pool"] = pool_name
            return details
        raise ValueError("No available proxy in this pool; profile import stopped")

    @pyqtSlot()
    def refresh(self) -> None:
        if QThread.currentThread() != self.thread():
            self.uiCall.emit(self.refresh)
            return
        session = get_server_session()
        if session != self._accounts_session:
            self._lock_refresh_timer.stop()
            self._accounts_cache = []
            self._selection_model.set_rows([])
            self._render_accounts()
        self._refresh_task.submit(lambda captured: (
            captured, self._server_accounts(ServerClient(captured))
            if captured.enabled else db_get_accounts()
        ))

    def _accept_accounts(self, result):
        self._accounts_session, self._accounts_cache = result
        self._accounts_index = {a["name"]: a for a in self._accounts_cache}
        self._selection_model.set_rows([{"name": a["name"]} for a in self._accounts_cache])
        has_locks = self._accounts_session.enabled and any(
            account.get("lock_user_id") or account.get("lock_expires_at") for account in self._accounts_cache
        )
        if has_locks:
            if not self._lock_refresh_timer.isActive():
                self._lock_refresh_timer.start()
        else:
            self._lock_refresh_timer.stop()
        self._render_accounts()
        if self._just_made in self._accounts_index:
            name, self._just_made = self._just_made, ""
            self.profileMade.emit(name)

    def _cached_account(self, name):
        if self._accounts_session != get_server_session():
            return None
        return self._accounts_index.get(name)

    @pyqtSlot(str, result="QVariantMap")
    def actionState(self, name):
        account = self._cached_account(name)
        return self._action_state(name, account, (self.canRun, self.canManage, self.canAdmin))

    def _action_state(self, name, account, permissions):
        if account is None:
            return {}
        can_run, can_manage, can_admin = permissions
        running = name in self._live_browsers
        starting = name in self._pending_starts or (running and self._live_browsers[name].page is None)
        stopping = running and self._browser_stops.get(name) is not None and self._browser_stops[name].is_set()
        operations = getattr(self, "operations", None)
        reserved = bool(operations and operations.isReserved(name))
        recorder = getattr(self, "recorder", None)
        recording = bool(recorder and recorder.active and recorder.profileName == name)
        locked = bool(account.get("lock_user_id") or account.get("lock_user_email"))
        waiting = name in getattr(self, "_start_waiting", ())
        occupied = running or starting or waiting or reserved or locked
        download = engine_download.state(str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")) if starting else {}
        download = {} if download.get("update") else download  # it opens in the present one
        status = ("Stopping" if stopping else f"Loading {download['percent']}%" if download.get("stage") == "Downloading"
                  else str(download["stage"]) if download.get("stage") else "Starting" if starting else "Waiting to open" if waiting else "Recording" if recording
                  else "Browser open" if running else operations.reservationLabel(name) if reserved else "Locked" if locked else "Available")
        return {"status": status,
                "startAllowed": can_run and not occupied and not self._busy,
                "stopAllowed": can_run and (running or starting or waiting) and not stopping,
                "editAllowed": can_manage and not occupied and not self._busy,
                "deleteAllowed": can_admin and not occupied and not self._busy,
                "unlockAllowed": can_run and locked and not (running or starting or reserved or self._busy)}

    def _render_accounts(self):
        accounts = self._accounts_cache
        session_matches = self._accounts_session == get_server_session()
        permissions = (self.canRun, self.canManage, self.canAdmin)
        rows: List[Dict[str, Any]] = []
        stage_counts: Dict[str, int] = {}
        for acc in accounts:
            stage_counts[str(acc.get("stage") or "No tag")] = stage_counts.get(str(acc.get("stage") or "No tag"), 0) + 1
        try:
            configured_stages = json.loads(db_get_setting("stages_json") or "[]")
        except Exception:
            configured_stages = []
        for stage in configured_stages if isinstance(configured_stages, list) else []:
            clean_stage = str(stage or "").strip()
            if clean_stage:
                stage_counts.setdefault(clean_stage, 0)
        if accounts and self._selected_stage and self._selected_stage not in stage_counts:
            self._selected_stage = ""  # the last profile with this tag has lost it
        self._stages_model.set_rows(
            [{"name": "All tags", "count": len(accounts), "selected": not self._selected_stage}]
            + [
                {"name": stage, "count": count, "selected": self._selected_stage == stage}
                for stage, count in sorted(stage_counts.items(), key=lambda item: item[0].lower())
            ]
        )
        sorted_accounts = sorted(accounts, key=lambda a: (by_number(a.get("stage") or "No tag"), by_number(a.get("name"))))
        for index, acc in enumerate(sorted_accounts, start=1):
            name = str(acc.get("name") or f"profile{index}")
            stage = str(acc.get("stage") or "")
            stage_label = stage or "No tag"
            if self._selected_stage and self._selected_stage != stage_label:
                continue
            running = name in self._live_browsers
            tags = []
            if stage:
                tags.append(stage)
            for key in ("tag", "type"):
                val = str(acc.get(key) or "")
                if val and val not in tags:
                    tags.append(val)
            engine = str(acc.get("_browser_engine") or acc.get("browser_engine") or "camoufox")
            settings = self._settings_dict(acc.get(browser_settings_key(engine))) or {}
            health = acc.get("health_check") if isinstance(acc.get("health_check"), dict) else settings.get("health_check")
            health_status = str(health.get("status") or "not checked").replace("_", " ").title() if isinstance(health, dict) else "Not checked"
            health_status = "Healthy" if health_status == "Ok" else health_status
            resource = self._browser_resources.get(name) if running else None
            resource_label, resource_tooltip = resource_presentation(resource)
            if resource_label:
                health_status = resource_label if health_status == "Not checked" else health_status + " · " + resource_label
            if engine == "cloakbrowser":
                browser_label = "CloakBrowser"
            elif engine == "native":
                browser_label = "Glint"
            else:
                browser_label = "Camoufox"
            rows.append({
                "name": name,
                "note": str(acc.get("_notes") or ""),
                "label": LABELS.get(str(acc.get("_label") or ""), ("", ""))[0],
                "labelTone": LABELS.get(str(acc.get("_label") or ""), ("", ""))[1],
                "id": str(acc.get("id") or f"#{index:04d}"),
                "browser": browser_label,
                "proxy": self._proxy_label(acc),
                "exit": exit_of(self._live_browsers.get(name)),
                "exitShared": str(getattr(self._live_browsers.get(name), "exit_shared_with", "") or ""),
                "health": health_status,
                "healthTooltip": resource_tooltip,
                "lastActive": str(acc.get("last_active") or "now" if running else acc.get("last_active") or "idle"),
                **self._action_state(name, self._accounts_index.get(name) if session_matches else None, permissions),
                "stage": stage or "No tag",
                "tags": "  ".join(f"#{tag}" for tag in tags) if tags else "#profile",
                "running": running,
                "lockedBy": str(acc.get("lock_user_name") or "").strip() or str(acc.get("lock_user_email") or "").partition("@")[0],
                "lockExpires": str(acc.get("lock_expires_at") or ""),
            })
        self._profile_rows = rows
        self._apply_search()
        self.modelChanged.emit()
        counts = (len(rows), len(self._live_browsers))
        if counts != self._last_counts:
            self._last_counts = counts
            self.countsChanged.emit()

    def _apply_search(self) -> None:
        query = self._search_query
        self._model.set_rows(
            row for row in self._profile_rows
            if not query or query in " ".join(str(row.get(key) or "") for key in ("name", "tags", "proxy", "note", "label")).casefold()
        )

    @pyqtSlot(str)
    def setSearch(self, query: str) -> None:  # noqa: N802
        self._search_query = str(query or "").strip().casefold()
        self._apply_search()

    @pyqtSlot(str)
    def setStageFilter(self, stage: str) -> None:  # noqa: N802
        stage = str(stage or "")
        if stage == "All tags":
            stage = ""
        self._selected_stage = stage
        self._render_accounts()

    @pyqtProperty(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    def _mutate(self, work, names=(), saved_name=""):
        if self._busy:
            self._emit_message("Wait for the current profile operation")
            return
        operations = getattr(self, "operations", None)
        try:
            if operations:
                operations._reserve(names)
        except ValueError as exc:
            self._emit_message(str(exc))
            return
        session = get_server_session()
        self._busy = True
        self.busyChanged.emit()

        def worker():
            try:
                message = work(ServerClient(session) if session.enabled else None)
                error = ""
            except Exception as exc:
                message, error = "", str(exc)
            def finish():
                if operations:
                    operations._release(names)
                self._busy = False
                self.busyChanged.emit()
                self._emit_message(error or message)
                if not error and session == get_server_session():
                    self.refresh()
                    if getattr(self, "proxies", None):
                        self.proxies.refresh()
                    if saved_name:
                        self.profileSaved.emit(saved_name)
            self.uiCall.emit(finish)
        threading.Thread(target=worker, daemon=True, name="profile-write").start()

    @pyqtSlot()
    @pyqtSlot(str)
    def createProfile(self, engine: str = "") -> None:
        if not self._ensure_allowed("manager"):
            return
        engine = str(engine or db_get_browser_engine()).lower()
        if engine not in BROWSER_ENGINES:
            self._emit_message("Unsupported browser engine")
            return
        def work(client):
            existing = client.profiles() if client else db_get_accounts()
            names = {str(a.get("name") or "").lower() for a in existing}
            index = len(names) + 1
            while f"profile{index}" in names:
                index += 1
            name = f"profile{index}"
            if client:
                client.create_profile({"name": name, "group_name": "Default", "browser_engine": engine})
            else:
                profile_trash.make_room(name)
                db_add_account({"name": name, "stage": "", "_browser_engine": engine})
            self._just_made = name
            return f"Profile {name} created"
        self._mutate(work)

    @pyqtSlot(str)
    def createProfiles(self, payload: str) -> None:  # noqa: N802
        """Create several local profiles; either all of them appear or none."""
        if not self._ensure_allowed("manager"):
            return
        from app.services.profile_batch import plan, settings_for_copy
        from app.storage import db

        try:
            form = json.loads(payload)
            if str(form.get("engine") or "") not in BROWSER_ENGINES:
                raise ValueError("Choose a browser")
            pool = str(form.get("pool") or "") if form.get("source") == "pool" else ""
            if form.get("source") == "pool" and not pool:
                raise ValueError("Choose a proxy group")
            plan(form, [], self._parse_proxy_value)
            like = self._cached_account(str(form["like"])) if form.get("like") else None
            if form.get("like") and not like:
                raise ValueError("The profile to copy no longer exists")
        except ValueError as exc:
            self.profilesCreated.emit(str(exc))
            return
        settings = settings_for_copy(self._settings_dict(like.get(browser_settings_key(form["engine"])))) if like else {}

        def in_team(client):
            accounts = plan(form, [str(row.get("name") or "") for row in client.profiles()], self._parse_proxy_value)
            created = 0
            try:
                for account in accounts:
                    proxy_id = ""
                    if pool:
                        proxy_id = self._take_server_proxy_from_pool(client, pool)
                    elif account.get("proxy_host"):
                        proxy_id = str(client.create_proxy({"value": account_proxy(account), "group_name": "Default"})["id"])
                    row = client.create_profile({"name": account["name"], "group_name": account["stage"] or "Default", "browser_engine": form["engine"], "settings": settings,
                                                 **({"proxy_id": proxy_id} if proxy_id else {})})
                    created += 1
                    if proxy_id:
                        client.update_proxy(proxy_id, {"assigned_profile_id": str(row["id"])})
            except (ServerClientError, ValueError) as exc:
                self.profilesCreated.emit(f"Created {created} of {len(accounts)} profiles. {exc}")
                return f"Created {created} profiles"
            self.profilesCreated.emit("")
            return f"Created {created} profiles"

        def work(client):
            if client:
                return in_team(client)
            created = []
            with db._STORAGE_LOCK:
                accounts = plan(form, [str(row.get("name") or "") for row in db_get_accounts()], self._parse_proxy_value)
                previous = db_get_setting("proxy_pools") if pool else None
                try:
                    for account in accounts:
                        if settings:
                            account[browser_settings_key(form["engine"])] = dict(settings)
                        if pool:
                            account.update(self._take_proxy_from_pool(pool, account["name"]))
                        profile_trash.make_room(account["name"])
                        created.append(account["name"])
                    db.db_add_accounts(accounts)
                except Exception as exc:
                    if pool:
                        db_set_setting("proxy_pools", previous or "{}")
                    text = f"The group has only {len(created)} free proxies" if pool and len(created) < len(accounts) else str(exc)
                    self.profilesCreated.emit(text)
                    return "No profiles were created"
            self.profilesCreated.emit("")
            return f"Created {len(created)} profiles"
        self._mutate(work)

    @pyqtSlot(str, result="QVariant")
    def copyForm(self, name: str) -> Dict[str, Any]:  # noqa: N802
        """What the window for new profiles is filled with to copy one."""
        from app.services.profile_batch import base_name

        account = self._cached_account(name) or {}
        return {"name": base_name(name), "tag": str(account.get("stage") or ""), "engine": str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")}

    def _take_server_proxy_from_pool(self, client, pool_name: str, rows: Optional[List[Dict[str, Any]]] = None) -> str:
        """Resolve an available pool connection or fail without a direct fallback. `rows`: a list read before, for many profiles."""
        for row in client.proxies() if rows is None else rows:
            if str(row.get("group_name") or "") != str(pool_name or ""):
                continue
            if str(row.get("assigned_profile_id") or ""):
                continue
            if is_proxy_quarantined(row):
                continue
            identity = str(row.get("id") or "")
            if identity:
                return identity
        raise ValueError("No available proxy in this pool; profile import stopped")

    @pyqtSlot(str, result="QVariantMap")
    def readAccounts(self, text: str) -> Dict[str, Any]:  # noqa: N802
        """What the columns of the pasted list seem to be, to be shown before anything is created."""
        return account_lines.read(text)

    @pyqtSlot(str, str, str, str)
    def importProfiles(self, lines: str, template: str, default_stage: str, proxy_pool: str) -> None:  # noqa: N802
        raw_lines = [line.strip() for line in str(lines or "").replace("\r", "\n").split("\n") if line.strip()]
        if not self._ensure_allowed("manager"):
            return
        if not raw_lines:
            self._emit_message("Profile import list is empty")
            return
        template = str(template or "").strip() or DEFAULT_ACCOUNT_TEMPLATE
        default_stage = str(default_stage or "").strip()
        proxy_pool = str(proxy_pool or "").strip()
        if server_enabled() and not self._server_client():
            self._emit_message("Cloud session is not configured; connect before importing profiles")
            return
        self._mutate(lambda client: self._import_lines(client, raw_lines, template, default_stage, proxy_pool))

    @staticmethod
    def _alive_cookies(text: str) -> List[Dict[str, Any]]:
        """Cookies of a pasted account that a browser would take; expired or broken ones are told in the window and left out."""
        if not text:
            return []
        try:
            return [cookie for cookie in ProfilesBridge._cookie_draft(text) if not 0 <= cookie.get("expires", -1) <= time.time()]
        except ValueError:
            return []

    def _import_lines(self, client, raw_lines: List[str], template: str, default_stage: str, proxy_pool: str) -> str:
        """In the background: a profile of a team takes several requests, and a hundred of them stopped the window."""
        added = 0
        errors = 0
        failed_lines = []
        engine = db_get_browser_engine()
        team_proxies = None  # read once and marked here: the list was asked for again for every profile
        taken = len(client.profiles()) if client else 0
        text = "\n".join(raw_lines)
        ready = account_lines.rows(text) if account_lines.read(text)["template"] == template else [(number, line, line, "", "") for number, line in enumerate(raw_lines, start=1)]
        for line_number, line, account_line, own_proxy, cookie_text in ready:
            try:
                cookies = ProfilesBridge._alive_cookies(cookie_text)
                parsed = parse_account_line(account_line, template)
                name = str(parsed.get("name") or parsed.get("email") or "").strip()
                if not name:
                    name = f"profile{(taken + added if client else len(db_get_accounts())) + 1}"
                account: Dict[str, Any] = {
                    "name": name,
                    "stage": default_stage,
                    "extra_fields": dict(parsed),
                }
                for key, value in parsed.items():
                    account[str(key)] = str(value)
                if not account.get("browser_engine"):
                    account.setdefault("_browser_engine", engine)
                if client:
                    payload = {
                        "name": name,
                        "group_name": default_stage or "Default",
                        "browser_engine": engine,
                        "settings": {"variables": dict(parsed)},
                    }
                    if (proxy_pool or own_proxy) and team_proxies is None:
                        team_proxies = client.proxies()
                    if own_proxy:
                        url = account_proxy(proxy_fields(own_proxy))
                        row = next((entry for entry in team_proxies if entry.get("value") in (url, own_proxy)), None)
                        if row is None:
                            row = client.create_proxy({"value": url, "group_name": "Default"})
                            team_proxies.append(row)
                        proxy_id = str(row["id"])
                    else:
                        proxy_id = self._take_server_proxy_from_pool(client, proxy_pool, team_proxies) if proxy_pool else ""
                    if proxy_id:
                        payload["proxy_id"] = proxy_id
                    created = client.create_profile(payload)
                    if cookies:  # they stay on this computer, as after moving from another browser
                        from app.storage.db import cloud_profile_scope
                        waiting_cookies.leave(checked_profile_storage(name, cloud_profile_scope(client.session.url, client.session.team_id, created["id"])), cookies)
                    if proxy_id:
                        for row in team_proxies:
                            if str(row.get("id") or "") == proxy_id:
                                row["assigned_profile_id"] = str(created.get("id") or "taken")
                        try:
                            client.update_proxy(proxy_id, {"assigned_profile_id": str(created.get("id") or "")})
                        except ServerClientError:
                            LOGGER.exception("Could not assign proxy to imported profile %s", name)
                else:
                    from app.storage import db
                    with db._STORAGE_LOCK:
                        previous_pools = db_get_setting("proxy_pools") if proxy_pool and not own_proxy else None
                        account.update({**proxy_fields(own_proxy), "proxy_pool": ""} if own_proxy else self._take_proxy_from_pool(proxy_pool, name))
                        try:
                            profile_trash.make_room(name)
                            db_add_account(account)
                            if cookies:
                                waiting_cookies.leave(checked_profile_dir_for_email(name), cookies)
                        except Exception:
                            if proxy_pool and not own_proxy:
                                try:
                                    db_set_setting("proxy_pools", previous_pools or "{}")
                                except Exception:
                                    LOGGER.exception("Could not restore proxy assignment after failed import")
                            raise
                added += 1
            except Exception:
                LOGGER.exception("Profile import failed for line %d", line_number)
                errors += 1
                failed_lines.append(line)
        self.profilesImportFinished.emit("\n".join(failed_lines))
        return f"Imported {added} profile(s)" + (f", {errors} failed" if errors else "")

    @pyqtSlot(str, str, result="QVariant")
    def getProfile(self, name: str, engine: str = "camoufox") -> Dict[str, Any]:  # noqa: N802
        target = str(name or "").strip()
        if server_enabled() and not self._ensure_allowed("manager"):
            return
        acc = self._cached_account(target)
        if not acc:
            return {}
        engine = str(engine or acc.get("_browser_engine") or acc.get("browser_engine") or "camoufox").lower()
        settings_key = browser_settings_key(engine)
        settings = acc.get(settings_key)
        if isinstance(settings, str):
            try:
                import json

                parsed = json.loads(settings)
                settings = parsed if isinstance(parsed, dict) else {}
            except Exception:
                settings = {}
        if not isinstance(settings, dict):
            settings = {}
        return {
            "id": str(acc.get("id") or ""),
            "engine": engine,
            "proxy_url": account_proxy(acc),
            "name": str(acc.get("name") or ""),
            "stage": str(acc.get("stage") or ""),
            "note": str(acc.get("_notes") or ""),
            "label": str(acc.get("_label") or ""),
            # A team server without notes would drop them silently, so the field is not offered there.
            "team_notes": "note" in (acc.get("_server_profile") or {}),
            "proxy_host": str(acc.get("proxy_host") or ""),
            "proxy_port": "" if acc.get("proxy_port") in (None, "") else str(acc.get("proxy_port")),
            "proxy_user": str(acc.get("proxy_user") or ""),
            "proxy_password": str(acc.get("proxy_password") or ""),
            "locale": str(settings.get("locale") or ""),
            "timezone": str(settings.get("timezone") or ""),
            "user_agent": str(settings.get("user_agent") or ""),
            "webgl_vendor": str(settings.get("webgl_vendor") or settings.get("gpu_vendor") or ""),
            "hardware_concurrency": "" if settings.get("hardware_concurrency") in (None, "", 0) else str(settings.get("hardware_concurrency")),
            "start_pages": "\n".join(start_pages.stored(settings.get(start_pages.KEY))),
            "own_extensions": isinstance(settings.get("extension_choice"), list),
            "extensions": [{"id": item["id"], "name": item["name"], "used": extensions.is_wanted(item, settings.get("extension_choice")), "changesProxy": extensions.guarded(item["id"])}
                           for item in extensions.items() if engine in item.get("engines", [])],
        }

    @pyqtSlot(str, result=str)
    def getProfileVariables(self, name: str) -> str:  # noqa: N802
        target = str(name or "").strip()
        if server_enabled() and not self._ensure_allowed("manager"):
            return
        acc = self._cached_account(target)
        if not acc:
            return "{}"
        hidden = {
            "id",
            "stage",
            "proxy_host",
            "proxy_port",
            "proxy_user",
            "proxy_password",
            "proxy_scheme",
            "proxy_pool",
            "camoufox_settings",
            "cloakbrowser_settings",
            "native_settings",
            "_browser_engine",
            "browser_engine",
            "last_active",
            "name",  # it has a field of its own, and scenarios know it anyway
        }
        variables: Dict[str, Any] = {}
        extra = acc.get("extra_fields")
        if isinstance(extra, dict):
            variables.update({key: value for key, value in extra.items() if key != "name"})
        for key, value in ({} if acc.get("_server_profile") else acc).items():  # a team profile has only the state of its lock there
            if key not in hidden and key != "extra_fields" and not key.startswith("_"):
                variables[str(key)] = value
        return json.dumps(variables, ensure_ascii=False, indent=2)

    @pyqtSlot(str, str, result=str)
    def getProfileBrowserSettingsJson(self, name: str, engine: str) -> str:  # noqa: N802
        target = str(name or "").strip()
        acc = self._cached_account(target)
        if not acc:
            return "{}"
        engine = str(engine or acc.get("_browser_engine") or acc.get("browser_engine") or "camoufox").lower()
        key = browser_settings_key(engine)
        settings = self._settings_dict(acc.get(key)) or {}
        return json.dumps(settings, ensure_ascii=False, indent=2)

    @pyqtSlot(str, result=str)
    def pinNativeProfileDefaultsJson(self, settings_json: str) -> str:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return ""
        from app.core.native.configuration import NativeConfiguration

        try:
            if not isinstance(settings_json, str) or len(settings_json) > 1024 * 1024:
                raise ValueError("Glint settings draft must be text up to 1,048,576 characters")
            overrides = json.loads(settings_json)
            if not isinstance(overrides, dict):
                raise ValueError("Browser settings must be a JSON object")
            effective = {**db_get_native_defaults(), **overrides}
            headless = effective.get("headless", False)
            if type(headless) is not bool:
                raise ValueError("Glint headless setting must be a boolean")
            environment = NativeConfiguration.from_settings(effective).environment_settings()
            prepared = {**overrides, **environment, "headless": headless, "persistent_context": True}
            result = json.dumps(prepared, ensure_ascii=False, indent=2, allow_nan=False)
            result.encode("utf-8")
            return result
        except (ValueError, TypeError, RecursionError) as error:
            self._emit_message(f"Cannot pin Glint environment: {error}")
            return ""

    @pyqtSlot(str, str, str)
    def saveProfileBrowserSettingsJson(self, name: str, engine: str, settings_json: str) -> None:  # noqa: N802
        if getattr(self, "operations", None) and self.operations.isReserved(name):
            self._emit_message("Profile is reserved by an operation; wait for completion")
            return
        target = str(name or "").strip()
        if not target:
            return
        try:
            payload = json.loads(str(settings_json or "{}"))
        except Exception as exc:
            self._emit_message(f"Browser settings JSON error: {exc}")
            return
        if not isinstance(payload, dict):
            self._emit_message("Browser settings must be a JSON object")
            return
        engine = str(engine or "camoufox").lower()
        settings_key = browser_settings_key(engine)
        if engine == "native":
            from app.core.native.configuration import NativeConfiguration

            try:
                NativeConfiguration.from_settings({**db_get_native_defaults(), **payload})
            except ValueError as exc:
                self._emit_message(f"Native browser settings error: {exc}")
                return
        if not self._ensure_allowed("manager"):
            return
        def work(client):
            if client:
                acc = next((a for a in client.profiles() if a["name"] == target), None)
                if not acc:
                    raise ValueError("Profile not found")
                client.update_profile(acc["id"], {"settings": payload})
            else:
                db_update_account(target, {settings_key: payload})
            return f"Browser overrides saved for {target}"
        self._mutate(work, [target])

    @pyqtSlot(str, str)
    def saveProfileVariables(self, name: str, variables_json: str) -> None:  # noqa: N802
        if getattr(self, "operations", None) and self.operations.isReserved(name):
            self._emit_message("Profile is reserved by an operation; wait for completion")
            return
        target = str(name or "").strip()
        if not target:
            return
        try:
            payload = json.loads(str(variables_json or "{}"))
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            self._emit_message("The text of the variables has a mistake, for example an extra comma or a missing quotation mark. Nothing was saved")
            return
        if not self._ensure_allowed("manager"):
            return
        before = self.getProfileVariables(target) or "{}"
        def work(client):
            if client:
                acc = next((a for a in client.profiles() if a["name"] == target), None)
                if not acc:
                    raise ValueError("Profile not found")
                settings = dict(acc.get("settings") or {})
                settings["variables"] = payload
                client.update_profile(acc["id"], {"settings": settings})
            else:
                updates = {"extra_fields": payload}
                protected = {"name", "id", "stage", "camoufox_settings", "cloakbrowser_settings", "native_settings", "browser_engine"}
                updates.update({k: v for k, v in payload.items() if k not in protected and not k.startswith(("_", "proxy_"))})
                shown = json.loads(before)
                updates["__delete_keys__"] = [key for key in shown if key not in payload and key not in protected]  # they lie in two places
                db_update_account(target, updates)
            return f"Variables saved for {target}"
        self._mutate(work, [target])

    @staticmethod
    def _read_cookie_rows(profile_name: str, engine: str = "") -> List[Dict[str, Any]]:
        import os
        import shutil
        import sqlite3
        import tempfile

        root = checked_profile_dir_for_email(profile_name)
        if not engine:
            account = next((account for account in db_get_accounts() if account["name"] == profile_name), {})
            engine = str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")
        if engine not in BROWSER_ENGINES:
            raise ValueError("Unsupported cookie browser engine")
        profile_dir = root / engine if engine in {"cloakbrowser", "native"} else root
        if profile_dir.is_symlink() or profile_dir.is_junction() or not profile_dir.resolve().is_relative_to(root.resolve()):
            raise ValueError("Cookie storage must remain inside its dedicated profile directory")
        waiting = waiting_cookies.read(root)  # brought from another browser, not opened since
        if not profile_dir.exists():
            return waiting

        def read_rows(db_path: Path, query: str):
            tmp_path: Optional[str] = None
            try:
                try:
                    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.0)
                except Exception:
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".sqlite3")
                    tmp_path = tmp.name
                    tmp.close()
                    shutil.copy2(str(db_path), tmp_path)
                    con = sqlite3.connect(f"file:{tmp_path}?mode=ro", uri=True, timeout=1.0)
                try:
                    cur = con.cursor()
                    cur.execute(query)
                    rows = list(cur.fetchall())
                    version = con.execute("PRAGMA user_version").fetchone()[0]
                    return version, rows
                finally:
                    con.close()
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except Exception:
                        pass

        rows_out: List[Dict[str, Any]] = []
        candidates = [("firefox", profile_dir / "cookies.sqlite")] if engine == "camoufox" else [
            ("chromium", profile_dir / "Cookies"),
            ("chromium", profile_dir / "Network" / "Cookies"),
            ("chromium", profile_dir / "Default" / "Cookies"),
            ("chromium", profile_dir / "Default" / "Network" / "Cookies"),
        ]
        for source, path in candidates:
            if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(profile_dir.resolve()):
                raise ValueError("Cookie storage must remain inside its dedicated profile directory")
            if not path.exists():
                continue
            try:
                if source == "firefox":
                    version, rows = read_rows(
                        path,
                        "SELECT host, name, value, path, expiry, isSecure, isHttpOnly FROM moz_cookies",
                    )
                    if not 1 <= version <= 17:
                        raise ValueError(f"Unsupported Firefox cookie schema version {version}")
                    for host, cookie_name, value, cookie_path, expiry, secure, http_only in rows:
                        if not isinstance(expiry, (int, float)) or not math.isfinite(expiry):
                            raise ValueError("Invalid cookie expiration timestamp")
                        # Firefox schema 16 migrated expiry from seconds to milliseconds.
                        expiry_seconds = expiry / 1000 if version >= 16 else expiry
                        rows_out.append({
                            "domain": str(host or ""),
                            "name": str(cookie_name or ""),
                            "value": str(value or ""),
                            "path": str(cookie_path or "/"),
                            "expires": expiry_seconds,
                            "secure": bool(secure),
                            "httpOnly": bool(http_only),
                        })
                else:
                    _, rows = read_rows(
                        path,
                        "SELECT host_key, name, value, encrypted_value, path, expires_utc, is_secure, is_httponly FROM cookies",
                    )
                    for host, cookie_name, value, encrypted, cookie_path, expires_utc, secure, http_only in rows:
                        cookie_value = str(value or "")
                        if not cookie_value and encrypted:
                            cookie_value = "<encrypted>"
                        expiry = expires_utc or 0
                        if not isinstance(expiry, (int, float)) or not math.isfinite(expiry):
                            raise ValueError("Invalid cookie expiration timestamp")
                        rows_out.append({
                            "domain": str(host or ""),
                            "name": str(cookie_name or ""),
                            "value": cookie_value,
                            "path": str(cookie_path or "/"),
                            "secure": bool(secure),
                            "httpOnly": bool(http_only),
                            "expires": (expiry / 1000000 - 11644473600) if expiry else -1,
                        })
            except Exception as exc:
                detail = f": {exc}" if isinstance(exc, ValueError) else "; close the browser and review a verified backup"
                raise RuntimeError("Cannot read cookie storage" + detail) from exc
        return [row for row in [*rows_out, *waiting] if row.get("domain") and row.get("name")]

    @pyqtSlot(str)
    def loadCookies(self, name):
        self._cookie_request_id += 1
        request_id = self._cookie_request_id
        session = get_server_session()
        if session.enabled:
            self.cookiesLoaded.emit(name, "", "Cookie editing supports local profiles only")
            return
        account = self._cached_account(name)
        if account is None:
            self.cookiesLoaded.emit(name, "", "Profile unavailable; refresh the list")
            return
        engine = str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")
        def worker():
            try:
                payload, error = json.dumps(self._read_cookie_rows(name, engine), ensure_ascii=False, indent=2), ""
            except Exception as exc:
                payload, error = "", str(exc)
            self.uiCall.emit(lambda: self.cookiesLoaded.emit(name, payload, error)
                             if session == get_server_session() and request_id == self._cookie_request_id else None)
        threading.Thread(target=worker, daemon=True, name="profile-cookies-read").start()

    @pyqtSlot(result="QVariantList")
    def proxyOptions(self):
        proxy_bridge = getattr(self, "proxies", None)
        options = [{"label": "Manual connection / no proxy", "pool": "", "value": ""}]
        if proxy_bridge is None or proxy_bridge._cache_session != get_server_session():
            return options
        for pool, details in sorted(proxy_bridge._pools_cache.items()):
            options.append({"label": pool + " / any available proxy", "pool": pool, "value": ""})
            for entry in details.get("proxies", []):
                value = entry.get("value", "")
                parsed = self._parse_proxy_value(value)
                if parsed:
                    options.append({"label": pool + " / " + self._proxy_label(parsed), "pool": pool, "value": value})
        return options

    @staticmethod
    def _form_error(form) -> str:
        """The first problem a person can fix in the profile form, or an empty string."""
        from app.services.form_words import language_tag, time_zone

        def value(key):
            return str(form.get(key) or "").strip()

        if not value("name"):
            return "Enter a profile name."
        try:
            start_pages.parse(form.get(start_pages.KEY) or "")
        except ValueError as error:
            return str(error)
        if len(str(form.get("note") or "")) > 5000:
            return "The note is longer than 5000 characters."
        if value("proxy") and not value("pool"):
            parsed = ProfilesBridge._parse_proxy_value(value("proxy"))
            if not parsed:
                from app.services.proxy_text import why_not

                return why_not(value("proxy")) or "The proxy address is not recognized."
        if value("locale") and not language_tag(value("locale")):
            return "Language must look like pl-PL or en-US."
        if value("timezone") and not time_zone(value("timezone")):
            return "This time zone is not known. Write a large city, for example Moscow, or a name like Europe/Warsaw"
        if value("hardware_concurrency"):
            if not value("hardware_concurrency").isdecimal() or not 1 <= int(value("hardware_concurrency")) <= 128:
                return "Processor cores must be a number from 1 to 128."
        return ""

    @pyqtSlot(str, result=str)
    def profileFormError(self, payload: str) -> str:  # noqa: N802
        try:
            return self._form_error(json.loads(payload))
        except (ValueError, TypeError, AttributeError):
            return "The profile form is invalid."

    @pyqtSlot(str)
    def checkProxy(self, value: str) -> None:  # noqa: N802
        """Connect through a proxy and report the country, timezone and address sites will see."""
        from app.services.proxy_text import why_not

        parsed = self._parse_proxy_value(value)
        if not parsed:
            self.proxyChecked.emit(value, {"ok": False, "message": why_not(value) or "The proxy address is not recognized."})
            return

        def work():
            from app.core.browser_proxy_service import BrowserProxyService
            from app.core.proxy_utils import parse_proxy

            started = time.monotonic()
            try:
                config, details = parse_proxy(account_proxy(parsed), profile_name="proxy-check")
                quiet = logging.getLogger("proxy_check")
                service = BrowserProxyService("proxy-check", config, details, quiet, quiet)
                service.prepare()
                data = service.fetch_country()
            except Exception as exc:
                data = {"error": str(exc)}
            zone = data.get("timezone")
            zone = str(zone.get("id") or "") if isinstance(zone, dict) else str(zone or "")
            if data.get("country_code"):
                kind = service.proxy_details.scheme if service.proxy_details else ""
                parts = [str(data.get("country") or data["country_code"]), str(data.get("city") or ""), zone, str(data.get("ip") or ""), "" if kind == parsed["proxy_scheme"] else kind.upper(),
                         f"{(time.monotonic() - started) * 1000:.0f} ms"]
                from app.services.proxy_health import network_kind

                network, owner = network_kind(data)
                report = {"ok": True, "country": parts[0], "message": "Works: " + " \u00b7 ".join(part for part in parts if part), "network": network, "owner": owner}
            else:
                from app.core.proxy_failure import reason
                report = {"ok": False, "message": f"{reason(str(data.get('error') or '')) or 'No connection'}. Check the address, login and whether the proxy is still paid."}
            self.uiCall.emit(lambda: self.proxyChecked.emit(value, report))
        threading.Thread(target=work, daemon=True, name="proxy-check").start()

    @pyqtSlot(str, str)
    def saveProfileForm(self, original, payload):
        if not self._ensure_allowed("manager"):
            return
        try:
            form = json.loads(payload)
            name = str(form["name"]).strip()
            error = self._form_error(form)
            if error:
                raise ValueError(error)
            from app.services.form_words import language_tag, time_zone
            for field, proper in (("locale", language_tag), ("timezone", time_zone)):
                if str(form.get(field) or "").strip():
                    form[field] = proper(form[field])
        except (ValueError, KeyError, TypeError) as exc:
            self._emit_message(str(exc))
            return
        def work(client):
            from app.storage import db
            from app.ui.bridge.proxies import ProxiesBridge
            accounts = self._server_accounts(client) if client else db_get_accounts()
            account = next((a for a in accounts if a["name"] == original), None)
            if not account:
                raise ValueError("Profile not found")
            engine = str(form.get("engine") or "camoufox")
            key = browser_settings_key(engine)
            settings = dict(self._settings_dict(account.get(key)) or {})
            # Glint refuses to start with values it cannot honour.
            native_unsupported = {"user_agent", "webgl_vendor", "hardware_concurrency"} if engine == "native" else set()
            for field in ("locale", "timezone", "user_agent", "webgl_vendor", "hardware_concurrency"):
                value = "" if field in native_unsupported else str(form.get(field) or "").strip()
                settings.pop(field, None)
                if value:
                    settings[field] = int(value) if field == "hardware_concurrency" else value
            if start_pages.KEY in form:
                settings.pop(start_pages.KEY, None)
                pages = start_pages.parse(form[start_pages.KEY])
                if pages:
                    settings[start_pages.KEY] = pages
            if "extension_choice" in form:
                settings.pop("extension_choice", None)
                if isinstance(form["extension_choice"], list):
                    settings["extension_choice"] = sorted({str(item) for item in form["extension_choice"]})
            if settings.get("hardware_concurrency", 1) < 1:
                raise ValueError("CPU cores must be positive")
            settings.pop("gpu_vendor", None)
            if settings.get("webgl_vendor"):
                settings["gpu_vendor"] = settings["webgl_vendor"]
            pool = str(form.get("pool") or "")
            value = str(form.get("proxy") or "").strip()
            if not pool and value and account.get("proxy_pool"):
                parsed_value = self._parse_proxy_value(value)
                if parsed_value and account_proxy(parsed_value) == account_proxy(account):
                    pool = str(account["proxy_pool"])
            def resolve(entries):
                selected = None
                if pool:
                    selected = next((e for e in entries if (not value or account_proxy(self._parse_proxy_value(e.get("value", ""))) == account_proxy(self._parse_proxy_value(value)))
                                     and e.get("assigned_to") in (None, "", original, account.get("id"))
                                     and not ProxiesBridge._is_quarantined(e)
                                     and not any(a["name"] != original and account_proxy(a) == account_proxy(self._parse_proxy_value(e.get("value", ""))) for a in accounts)), None)
                    if selected is None:
                        raise ValueError("No available proxy in this pool; choose another connection")
                raw = selected["value"] if selected else value
                parsed = self._parse_proxy_value(raw) if raw else {}
                if raw and not parsed:
                    raise ValueError("Use scheme://user:password@host:port or host:port:user:password")
                return selected, parsed
            if client:
                entries = [{**p, "assigned_to": p.get("assigned_profile_id")} for p in client.proxies() if p.get("group_name") == pool]
                selected, parsed = resolve(entries)
                proxy_id = selected["id"] if selected else None
                if parsed and not selected:
                    url = account_proxy(parsed)
                    match = next((p for p in client.proxies() if p.get("value") == url), None)
                    proxy_id = (match or client.create_proxy({"value": url, "group_name": "Default"}))["id"]
                written = {}
                if "note" in (account.get("_server_profile") or {}):
                    written = {field: str(form[field] or "").strip() for field in ("note", "label") if field in form}
                client.update_profile(account["id"], {"name": name, "group_name": form.get("stage") or "Default",
                                      "browser_engine": engine, "settings": settings, "proxy_id": proxy_id, **written})
            else:
                with db._STORAGE_LOCK:
                    pools = json.loads(db_get_setting("proxy_pools") or "{}")
                    selected, parsed = resolve(pools.get(pool, {}).get("proxies", []))
                    updates = {"name": name, "stage": form.get("stage") or "", "_browser_engine": engine,
                               key: settings, "proxy_host": "", "proxy_port": None, "proxy_user": "",
                               "proxy_password": "", "proxy_scheme": "socks5", "proxy_pool": pool, **parsed}
                    if "note" in form:  # kept on this computer; team profiles keep theirs on the server
                        updates["_notes"] = str(form["note"] or "").strip()
                    db_update_account(original, updates)
                    for details in pools.values():
                        for entry in details.get("proxies", []):
                            if entry.get("assigned_to") == original:
                                entry["assigned_to"] = ""
                    if selected is not None:
                        selected["assigned_to"] = name
                    db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
            return f"Profile {name} saved"
        self._mutate(work, list({original, name}), original)

    @pyqtSlot(str, result=str)
    def getProfileCookiesJson(self, name: str) -> str:  # noqa: N802
        try:
            if server_enabled():
                raise ValueError("Cookie editing supports local profiles only")
            return json.dumps(self._read_cookie_rows(str(name or "")), ensure_ascii=False, indent=2)
        except Exception as exc:
            self._emit_message(f"Cannot read cookies: {exc}")
            return ""

    @staticmethod
    def _cookie_draft(raw: str) -> List[Dict[str, Any]]:
        if not str(raw or "").strip():
            raise ValueError("Cookies JSON is empty; use [] only to explicitly clear cookies")
        from app.services.cookie_formats import read_cookies

        cookies = read_cookies(raw)
        clean = []
        for index, cookie in enumerate(cookies, start=1):
            if not isinstance(cookie, dict) or any(not isinstance(cookie.get(key), str) for key in ("name", "domain", "value")):
                raise ValueError(f"Cookie {index} needs string name, domain and value fields")
            item = {"name": cookie["name"].strip(), "domain": cookie["domain"].strip(),
                    "value": cookie["value"], "path": cookie.get("path", "/")}
            if not item["name"] or not item["domain"] or not isinstance(item["path"], str) or not item["path"].startswith("/"):
                raise ValueError(f"Cookie {index} needs a name, domain and absolute path")
            if item["value"] == "<encrypted>":
                raise ValueError(f"Cookie {index} is an encrypted preview, not a reusable value")
            for key in ("httpOnly", "secure"):
                if key in cookie:
                    if not isinstance(cookie[key], bool):
                        raise ValueError(f"Cookie {index}: {key} must be a boolean")
                    item[key] = cookie[key]
            if "sameSite" in cookie:
                if not isinstance(cookie["sameSite"], str) or cookie["sameSite"] not in {"Strict", "Lax", "None"}:
                    raise ValueError(f"Cookie {index}: sameSite must be Strict, Lax or None")
                item["sameSite"] = cookie["sameSite"]
            if "expires" in cookie:
                expiry = cookie["expires"]
                if isinstance(expiry, bool) or not isinstance(expiry, (int, float)) or not math.isfinite(expiry) or (expiry < 0 and expiry != -1):
                    raise ValueError(f"Cookie {index}: expires must be Unix seconds or -1")
                item["expires"] = expiry
            clean.append(item)
        return clean

    @staticmethod
    async def _replace_cookie_jar(context, cookies):
        original = await context.cookies()
        try:
            await context.clear_cookies()
            if cookies:
                await context.add_cookies(cookies)
        except Exception:
            try:
                await context.clear_cookies()
                if original:
                    await context.add_cookies(original)
            except Exception as exc:
                raise RuntimeError("Cookie replacement failed and the original cookies could not be restored") from exc
            raise

    @pyqtSlot(str, str)
    def saveProfileCookiesJson(self, name: str, cookies_json: str) -> None:  # noqa: N802
        if server_enabled():
            self._emit_message("Cookie editing supports local profiles only")
            return
        if not self._ensure_allowed("manager"):
            return
        target = str(name or "").strip()
        try:
            cookies = self._cookie_draft(cookies_json)
        except Exception as exc:
            self._emit_message(f"Cookies JSON error: {exc}")
            return
        if target in getattr(self, "_pending_starts", {}):
            self._emit_message("Wait for the profile browser to finish starting")
            return
        def work(client):
            if client:
                raise ValueError("Cookie editing supports local profiles only")
            acc = next((item for item in db_get_accounts() if str(item.get("name") or "") == target), None)
            if not acc:
                raise ValueError("Profile not found")
            engine = str(acc.get("_browser_engine") or acc.get("browser_engine") or "camoufox")
            settings = self._settings_dict(acc.get(browser_settings_key(engine)))
            async def run():
                browser = None
                try:
                    browser = BrowserInterface(profile_name=target, proxy=self._proxy_for(acc), keep_browser_open=False,
                                               browser_engine=engine, browser_settings=settings)
                    await browser.start()
                    context = getattr(browser, "context", None)
                    if context is None:
                        raise RuntimeError("Browser context is not initialized")
                    await self._replace_cookie_jar(context, cookies)
                finally:
                    if browser is not None:
                        await browser.close(force=True)
            asyncio.run(run())
            return f"Local cookies saved for {target}"
        self._mutate(work, [target])

    @pyqtSlot(str, str, str, str, str, str, str, str, str, str, str, str, str)
    def saveProfile(
        self,
        original_name: str,
        name: str,
        stage: str,
        proxy_host: str,
        proxy_port: str,
        proxy_user: str,
        proxy_password: str,
        engine: str,
        locale: str,
        timezone: str,
        user_agent: str,
        webgl_vendor: str,
        hardware_concurrency: str,
    ) -> None:  # noqa: N802
        if getattr(self, "operations", None) and self.operations.isReserved(original_name):
            self._emit_message("Profile is reserved by an operation; wait for completion")
            return
        original_name = str(original_name or "").strip()
        if server_enabled() and not self._ensure_allowed("manager"):
            return
        clean_name = str(name or "").strip()
        if not original_name or not clean_name:
            self._emit_message("Profile name is required")
            return
        updates: Dict[str, Any] = {
            "name": clean_name,
            "stage": str(stage or "").strip(),
            "_browser_engine": str(engine or "camoufox").lower(),
            "proxy_host": str(proxy_host or "").strip(),
            "proxy_user": str(proxy_user or "").strip(),
            "proxy_password": str(proxy_password or "").strip(),
        }
        port_text = str(proxy_port or "").strip()
        if port_text:
            try:
                updates["proxy_port"] = int(port_text)
            except Exception:
                self._emit_message("Proxy port must be a number")
                return
        else:
            updates["proxy_port"] = None

        browser_settings: Dict[str, Any] = {}
        for key, value in {
            "locale": locale,
            "timezone": timezone,
            "user_agent": user_agent,
            "webgl_vendor": webgl_vendor,
            "gpu_vendor": webgl_vendor,
        }.items():
            value = str(value or "").strip()
            if value:
                browser_settings[key] = value
        cpu_text = str(hardware_concurrency or "").strip()
        if cpu_text:
            try:
                browser_settings["hardware_concurrency"] = int(cpu_text)
            except Exception:
                self._emit_message("CPU cores must be a number")
                return
        settings_key = browser_settings_key(str(engine or "").lower())
        if browser_settings:
            updates[settings_key] = browser_settings
        else:
            updates["__delete_keys__"] = [settings_key]
        client = self._server_client()
        if server_enabled() and client:
            acc = self._server_account(original_name)
            if not acc:
                self._emit_message("Profile not found")
                return
            profile = acc.get("_server_profile") if isinstance(acc.get("_server_profile"), dict) else {}
            existing_settings = profile.get("settings") if isinstance(profile.get("settings"), dict) else {}
            merged_settings = dict(existing_settings)
            merged_settings.update(browser_settings)
            try:
                proxy_id = self._server_proxy_id_from_fields(
                    client,
                    stage=stage,
                    proxy_host=proxy_host,
                    proxy_port=proxy_port,
                    proxy_user=proxy_user,
                    proxy_password=proxy_password,
                )
                client.update_profile(str(acc.get("id") or ""), {
                    "name": clean_name,
                    "group_name": str(stage or "").strip() or "Default",
                    "browser_engine": str(engine or "camoufox").lower(),
                    "proxy_id": proxy_id,
                    "settings": merged_settings,
                })
            except ServerClientError as exc:
                self._emit_message(f"Cannot save server profile: {exc}")
                return
            self._emit_message(f"Server profile {clean_name} saved")
            self.refresh()
            return
        try:
            db_update_account(original_name, updates)
        except Exception as exc:
            self._emit_message(f"Cannot save profile: {exc}")
            return
        self._emit_message(f"Profile {clean_name} saved")
        self.refresh()

    @pyqtSlot(str)
    def deleteProfile(self, name: str) -> None:
        name = name.strip()
        if not name or not self._ensure_allowed("admin"):
            return
        def work(client):
            if client:
                account = next((a for a in client.profiles() if a["name"] == name), None)
                if not account:
                    raise ValueError("Profile not found")
                client.delete_profile(account["id"])
            else:
                from app.storage import db
                with db._STORAGE_LOCK:
                    profile_trash.delete(name)
                    pools = json.loads(db_get_setting("proxy_pools") or "{}")
                    for pool in pools.values():
                        for entry in pool.get("proxies", []):
                            if entry.get("assigned_to") == name:
                                entry["assigned_to"] = ""
                    db_set_setting("proxy_pools", json.dumps(pools, ensure_ascii=False))
            return f"Profile {name} deleted" if client else f"Profile {name} moved to Deleted profiles"
        self._mutate(work, [name])

    @pyqtSlot(result="QVariantList")
    def visibleNames(self) -> list:  # noqa: N802
        return [str(row.get("name") or "") for row in self._model.rows()]

    def _change_many(self, names, role: str, work, text: str, action: str, value: str = "") -> None:
        names = [str(name) for name in names]
        if not names or not self._ensure_allowed(role):
            return
        self._mutate(lambda client: profile_bulk.in_team(client, names, action, value) if client else text.format(work(names)), names)

    @pyqtSlot("QVariantList", str)
    def tagProfiles(self, names, tag: str) -> None:  # noqa: N802
        self._change_many(names, "manager", lambda rows: profile_bulk.set_tag(rows, tag), "Tag changed for {} profiles", "tag", tag)

    @pyqtSlot(result="QVariantList")
    def proxyGroups(self):  # noqa: N802
        return [] if server_enabled() else profile_bulk.groups(self._parse_proxy_value)

    @pyqtSlot("QVariantList", str)
    def setProfileProxies(self, names, pool: str) -> None:  # noqa: N802
        self._change_many(names, "manager", lambda rows: profile_bulk.set_proxies(rows, pool, self._parse_proxy_value),
                          "Each of {} profiles has its own proxy from " + pool.replace("{", "{{").replace("}", "}}") if pool else "Proxy removed from {} profiles", "proxy", pool)

    @pyqtSlot("QVariantList")
    def deleteProfiles(self, names) -> None:  # noqa: N802
        self._change_many(names, "admin", profile_bulk.delete, "{} profiles moved to Deleted profiles", "delete")

    @pyqtSlot(str)
    def openDownloads(self, name: str) -> None:  # noqa: N802
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        from app.core.downloads import folder_for

        folder = folder_for(str(name))
        if not folder.is_dir():
            self._emit_message("This profile has not downloaded anything yet")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self._emit_message(f"Cannot open the folder {folder}")

    @pyqtProperty(int, notify=modelChanged)
    def oldBrowserProfiles(self) -> int:  # noqa: N802
        """Local profiles that could go to Glint, for a hint that is shown until it is closed."""
        from app.core.video_card import has_video_card
        from app.storage import db

        if server_enabled() or db.db_get_setting(MOVE_HINT) == "off":
            return 0
        found = sum(str(row.get("_browser_engine") or row.get("browser_engine") or "camoufox") != "native" for row in self._accounts_cache)
        if found and self._video_card is None:
            self._video_card = has_video_card()  # without a card Glint is not advised
        return found if self._video_card else 0

    @pyqtSlot()
    def closeMoveHint(self) -> None:  # noqa: N802
        from app.storage import db

        db.db_set_setting(MOVE_HINT, "off")
        self.modelChanged.emit()

    @pyqtSlot(str, result=str)
    def browserMove(self, name: str) -> str:  # noqa: N802
        """Where a local profile can go: to Glint, and from Glint back to the browser it was used in before."""
        from app.services import browser_change

        account = self._cached_account(name)
        if not account or server_enabled():
            return ""
        try:
            engine = browser_change.engine_of(account)
            return browser_change.previous(name, engine) if engine == "native" else "native"
        except (OSError, ValueError):
            return ""

    @pyqtSlot("QVariantList", str)
    def changeBrowser(self, names, engine: str) -> None:  # noqa: N802
        """Local profiles only: in a team the sign-ins of the other browser belong to everybody."""
        names = [str(name) for name in names]
        if not names or not self._ensure_allowed("manager"):
            return
        if server_enabled():
            self._emit_message("The browser can be changed only in profiles on this computer")
            return
        opened = [name for name in names if name in self._live_browsers or name in self._pending_starts]
        if opened:
            self._emit_message(f"Close these profiles first: {', '.join(opened[:5])}")
            return

        def work(_client):
            from app.services import browser_change

            result = browser_change.change(names, engine)
            label, done, unready = browser_change.NAMES[engine], len(result["done"]), result["unready"]
            if unready:
                return f"Moved to {label}: {done}. Open and close these once, then try again: {', '.join(unready[:5])}"
            return f"Moved to {label}: {done}. Sign-ins and tabs will be there at the next opening, which can take up to half a minute" if done else f"These profiles are already in {label}"
        self._mutate(work, names)

    @pyqtSlot(str, result="QVariantMap")
    def glintDevice(self, name: str) -> Dict[str, str]:  # noqa: N802
        """What sites see of the computer in this profile; empty for other browsers and before the first opening."""
        from app.services.glint_about import about
        from app.storage import db

        account = self._cached_account(name)
        if not account or str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox") != "native":
            return {}
        settings = account.get("native_settings") or {}
        try:
            settings = {**db.db_get_native_defaults(), **(json.loads(settings) if isinstance(settings, str) else settings)}
            return about(db.checked_profile_storage(name, account.get("_storage_scope")), settings)
        except (OSError, ValueError, RuntimeError) as error:
            LOGGER.warning("The device of a Glint profile was not read: %s", type(error).__name__)
            return {}

    @pyqtSlot(str, result=bool)
    def chooseAnotherDevice(self, name: str) -> bool:  # noqa: N802
        """Sites will see another computer. Cookies stay, so a site may ask to confirm the sign-in."""
        from app.core.glint_install import resolve_executable
        from app.services.glint_about import choose_another
        from app.storage import db

        if not self._ensure_allowed("operator"):
            return False
        account = self._cached_account(name)
        reserved = bool(getattr(self, "operations", None)) and self.operations.isReserved(name)
        if not account or not self.glintDevice(name):
            self._emit_message("Open the profile once: its computer is chosen then")
            return False
        if name in self._live_browsers or name in getattr(self, "_start_waiting", ()) or reserved:
            self._emit_message("Close the profile first")
            return False
        settings = account.get("native_settings") or {}
        try:
            settings = {**db.db_get_native_defaults(), **(json.loads(settings) if isinstance(settings, str) else settings)}
            different = choose_another(db.checked_profile_storage(name, account.get("_storage_scope")), resolve_executable(settings))
        except (OSError, ValueError, RuntimeError) as error:
            LOGGER.warning("Another device was not chosen: %s", type(error).__name__)
            self._emit_message(f"Cannot update profile: {error}")
            return False
        self._emit_message(f"From the next opening sites will see another computer in {name}" if different else f"Only the drawing of text is another now in {name}: this computer has nothing else to choose from")
        return True

    @pyqtSlot("QVariantList")
    def clearCache(self, names) -> None:  # noqa: N802
        """Pages and pictures that the browsers keep to load faster. Works for own and team profiles on this computer."""
        names = [str(name) for name in names]
        if not names or not self._ensure_allowed("operator"):
            return
        scopes = {str(acc.get("name") or ""): acc.get("_storage_scope") for acc in self._accounts_cache}

        def work(_client):
            from app.storage import db

            if any(name not in scopes for name in names):
                raise ValueError("The list of profiles has changed. Select them again")
            freed, busy = profile_cache.clear(db.checked_profile_storage(name, scopes[name]) for name in names)
            if busy:
                return f"Freed {profile_cache.words(freed)}. Some files are still in use, try again later"
            return f"Freed {profile_cache.words(freed)}. Sign-ins and tabs are in place" if freed else "The cache is already empty"
        self._mutate(work, names)

    @pyqtSlot("QVariantList", result=int)
    def openWithoutProxy(self, names) -> int:  # noqa: N802
        """How many of these would show sites one address, this computer's. 0 when there is nothing to ask."""
        if getattr(self, "shared_ip", None) is None or not self.shared_ip.enabled or db_get_setting(MANY_DIRECT) == "true":
            return 0
        bare = [name for name in dict.fromkeys(map(str, names)) if self.actionState(name).get("startAllowed") and not account_proxy(self._cached_account(name) or {})]
        return len(bare) if len(bare) > 1 else 0

    @pyqtSlot()
    def allowWithoutProxy(self) -> None:  # noqa: N802
        """The answer will not change next time, as with one profile."""
        db_set_setting(MANY_DIRECT, "true")

    @pyqtSlot("QVariantList")
    def startProfiles(self, names) -> None:  # noqa: N802
        """Open every selected profile that can be started; running and locked ones are left alone.

        A few at a time: a hundred browsers starting together would stop the whole computer.
        """
        wanted = [name for name in dict.fromkeys(map(str, names)) if self.actionState(name).get("startAllowed")]
        if not wanted:
            return
        self._start_total = len(wanted) + (self._start_total if self._start_waiting else 0)
        self._start_waiting.extend(wanted)
        self._start_timer.start()
        self._start_next()
        self._render_accounts()

    STARTS_AT_ONCE = 3

    def _start_next(self) -> None:
        while self._start_waiting:
            starting = len(self._pending_starts) + sum(browser.page is None for browser in self._live_browsers.values())
            if starting >= self.STARTS_AT_ONCE:
                return
            if (starting or self._live_browsers) and not room_for_browser():
                opened = self._start_total - len(self._start_waiting)
                self._start_waiting.clear()
                self._start_timer.stop()
                self._render_accounts()
                self._emit_message(f"Little free memory is left. Opened {opened} of {self._start_total}. Close something and open the rest")
                return
            name = self._start_waiting.pop(0)
            if self.actionState(name).get("startAllowed"):
                if self._start_total > 1:
                    self._many_names.add(name)
                self.startProfile(name)
        self._start_timer.stop()

    @pyqtSlot("QVariantList")
    def stopProfiles(self, names) -> None:  # noqa: N802
        for name in map(str, names):
            if self.actionState(name).get("stopAllowed"):
                self.stopProfile(name)

    def _tell_about_disk(self) -> None:
        """The browser does not say that nothing can be written any more: sign-ins and tabs are simply lost. At most once an hour."""
        if time.monotonic() < getattr(self, "_disk_quiet_until", 0.0):
            return
        try:
            free = shutil.disk_usage(DATA_ROOT).free
        except OSError:
            return
        if free < LITTLE_SPACE:
            self._disk_quiet_until = time.monotonic() + 3600
            QTimer.singleShot(CARD_NOTE_DELAY, lambda: self._emit_message(f"Only {free // 2**20} MB are left on the disk with the profiles. Free some space, or new sign-ins and tabs may not be saved"))

    def _tell_about_card(self, name: str) -> None:
        """Once in a run: Glint profiles made before this was known are still opened on servers."""
        if getattr(self, "_card_told", False):
            return
        account = next((item for item in getattr(self, "_accounts_cache", None) or [] if item.get("name") == name), {})
        if (account.get("_browser_engine") or account.get("browser_engine")) != "native" or self.hasVideoCard:
            return
        self._card_told = True
        QTimer.singleShot(CARD_NOTE_DELAY, lambda: self._emit_message("This computer has no video card, and in Glint profiles sites see that. CloakBrowser is better here"))

    @pyqtSlot(str)
    def startProfile(self, name: str) -> None:  # noqa: N802
        if getattr(self, "operations", None) and self.operations.isReserved(name):
            self._emit_message("Profile is reserved by a queued run or workspace operation")
            return
        name = str(name or "").strip()
        if not name or name in self._live_browsers:
            return
        if server_enabled() and not self._ensure_allowed("operator"):
            return
        if name in self._pending_starts:
            return
        operations = getattr(self, "operations", None)
        try:
            if operations:
                operations._reserve([name])
        except ValueError as exc:
            self._emit_message(str(exc))
            return
        session = get_server_session()
        canceled = threading.Event()
        self._pending_starts[name] = canceled
        self._render_accounts()
        self._emit_message(f"Preparing browser for {name}")
        ProfilesBridge._tell_about_card(self, name)
        ProfilesBridge._tell_about_disk(self)

        def worker():
            client = ServerClient(session) if session.enabled else None
            profile_id = ""
            shared = None
            try:
                accounts = self._server_accounts(client) if client else db_get_accounts()
                acc = next((a for a in accounts if a.get("name") == name), None)
                if not acc:
                    raise ValueError("Profile not found")
                issue = self._profile_storage_issue(name, engine=str(acc.get("_browser_engine") or "camoufox"),
                                                    storage_scope=acc.get("_storage_scope"))
                if issue:
                    raise ValueError("Profile storage is damaged: " + issue)
                if client:
                    client.lock_profile(acc["id"], ttl_minutes=LOCK_TTL_MINUTES)
                    profile_id = acc["id"]
                    from app.services import team_sessions
                    shared = team_sessions.begin(client, acc, profile_id, lambda text: self.uiCall.emit(lambda: self._emit_message(text)))
                    client.start_profile(profile_id)
                error = ""
            except Exception as exc:
                acc, error = None, str(exc)
            def finish():
                self._pending_starts.pop(name, None)
                if operations:
                    operations._release([name])
                if error or canceled.is_set() or session != get_server_session():
                    getattr(self, "automation_requests", {}).pop(name, None)
                    if profile_id:
                        threading.Thread(target=lambda: self._release_server_lock(client, profile_id), daemon=True).start()
                    if error:
                        self._emit_message(f"Cannot start {name}: {error}")
                    return
                if client:
                    self._live_server_profile_ids[name] = profile_id
                    self._live_server_clients[name] = client
                    self._live_team_sessions[name] = shared
                    self._ensure_heartbeat_timer()
                self._start_prepared(name, acc)
            self.uiCall.emit(finish)
        threading.Thread(target=worker, daemon=True, name="profile-prepare").start()

    def _start_prepared(self, name, acc):
        proxy = self._proxy_for(acc)
        requested = getattr(self, "automation_requests", {}).pop(name, None)
        engine = str(acc.get("_browser_engine") or acc.get("browser_engine") or "camoufox")
        settings = self._settings_dict(acc.get(browser_settings_key(engine)))
        if requested:
            settings = {**(settings or {}), "headless": True}
        try:
            browser = BrowserInterface(
                profile_name=name,
                proxy=proxy,
                keep_browser_open=True,
                browser_engine=engine,
                browser_settings=settings,
                storage_scope=acc.get("_storage_scope"),
                restore_tabs=restore_tabs_enabled(),
            )
        except Exception as exc:
            self._on_browser_failed(name, None, exc)
            return
        browser.allow_automation = requested is not None
        browser.start_pages = start_pages.stored((settings or {}).get(start_pages.KEY)) or common_start_pages()
        browser.bookmarks = common_bookmarks()
        browser.greeting = first_tab_words()
        many = name in getattr(self, "_many_names", ())
        if many:
            self._many_names.discard(name)
        browser.person_present = requested is None  # an agent would wait forever for an answer
        browser.opened_with_others = bool(many)
        stopped = threading.Event()
        self._browser_stops[name] = stopped
        if requested is None and getattr(self, "shared_ip", None):
            self.shared_ip.watch(name, browser, stopped, many, self._live_server_clients.get(name), self._live_server_profile_ids.get(name, ""))
        browser.add_ready_callback(lambda: self.uiCall.emit(self._render_accounts))
        browser.on_file_saved = lambda path: self.uiCall.emit(lambda: self._emit_message(f"File saved in Downloads, CamouFlow, {path.parent.name}: {path.name}"))
        browser.on_file_lost = lambda text: self.uiCall.emit(lambda: self._emit_message(text))
        browser.add_close_callback(stopped.set)
        browser.add_process_exit_callback(stopped.set)
        browser.add_resource_callback(lambda resource: self.browserResourceUpdated.emit(name, (browser, resource)))
        self._live_browsers[name] = browser
        self._emit_message(f"Starting browser for {name}")
        self._render_accounts()

        def worker() -> None:
            async def run():
                try:
                    starting = asyncio.create_task(browser.start())
                    while not starting.done():
                        if stopped.is_set() and browser.preparing_engine:
                            starting.cancel()  # the shared download itself goes on
                        await asyncio.wait([starting], timeout=0.1)
                    if not starting.cancelled():
                        starting.result()
                    while not stopped.is_set():
                        await asyncio.sleep(0.1)
                finally:
                    await browser.close(force=True)
            try:
                asyncio.run(run())
            except Exception as exc:
                LOGGER.exception("Browser session failed for %s", name)
                self.uiCall.emit(lambda exc=exc: self._on_browser_failed(name, browser, exc))
            else:
                self.uiCall.emit(lambda: self._on_browser_closed(name, browser))

        thread = threading.Thread(target=worker, daemon=True, name="profile-browser")
        self._browser_threads[name] = thread
        thread.start()

    SHUTDOWN_SECONDS = 15.0
    RELEASE_SECONDS = 10.0

    def shutdown(self) -> None:
        """Close open profiles on application exit so their tabs and cookies are saved."""
        self._start_waiting.clear()
        self._start_timer.stop()
        for stopped in list(self._browser_stops.values()):
            stopped.set()
        deadline = time.monotonic() + self.SHUTDOWN_SECONDS
        for thread in list(self._browser_threads.values()):
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
        # The event loop is over, so nothing else frees team profiles: colleagues would wait for the lock to expire.
        releases = []
        for name in list(self._live_server_profile_ids):
            profile_id, client = self._live_server_profile_ids.pop(name), self._live_server_clients.pop(name, None)
            if profile_id and client:
                releases.append(threading.Thread(target=self._release_server_lock, args=(client, profile_id, self._live_team_sessions.pop(name, None)),
                                                 daemon=True, name="profile-unlock"))
                releases[-1].start()
        deadline = time.monotonic() + self.RELEASE_SECONDS
        for thread in releases:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))

    def _proxy_for(self, acc: Dict[str, Any]) -> str:
        return account_proxy(acc)

    def _on_browser_failed(self, name: str, browser: Optional[BrowserInterface], exc: Exception) -> None:
        self._browser_stops.pop(name, None)
        self._browser_threads.pop(name, None)
        if self._live_browsers.get(name) is browser:
            self._live_browsers.pop(name, None)
        self._server_release_profile(name)
        self._browser_resources.pop(name, None)
        self._emit_message(f"Cannot start {name}: {exc}")
        self.refresh()
        trouble = getattr(self, "proxy_trouble", None)
        if trouble is not None and getattr(browser, "person_present", False) and not getattr(browser, "opened_with_others", False):
            trouble.ask(name, str(exc))

    def _on_browser_closed(self, name: str, browser: BrowserInterface) -> None:
        self._browser_stops.pop(name, None)
        self._browser_threads.pop(name, None)
        if self._live_browsers.get(name) is browser:
            self._live_browsers.pop(name, None)
        self._server_release_profile(name)
        self._browser_resources.pop(name, None)
        self._emit_message(f"Browser closed for {name}")
        self.refresh()

    @pyqtSlot(str, object)
    def _on_browser_resource_updated(self, name: str, resource: object) -> None:
        if not isinstance(resource, tuple) or len(resource) != 2:
            return
        browser, resource = resource
        if browser is None or not isinstance(resource, dict) or self._live_browsers.get(name) is not browser:
            return
        previous = self._browser_resources.get(name, {})
        self._browser_resources[name] = dict(resource)
        if resource.get("over_limit") and not previous.get("over_limit"):
            self._emit_message(f"{name} exceeds browser RAM limit: {resource.get('memory_mb')} MB / {resource.get('memory_limit_mb')} MB")
        if not self._resource_render_timer.isActive():
            self._resource_render_timer.start()

    @staticmethod
    def _profile_storage_issue(name: str, *, engine: str, storage_scope=None) -> str:
        root = checked_profile_storage(name, storage_scope)
        profile_dir = root
        if engine in {"cloakbrowser", "native"}:
            profile_dir = profile_dir / engine
        if profile_dir.is_symlink() or profile_dir.is_junction() or not profile_dir.resolve().is_relative_to(root.resolve()):
            raise ValueError("Browser directory must not escape its dedicated profile storage")
        preferences = profile_dir / "Default" / "Preferences"
        if not preferences.exists() or not preferences.is_file():
            return ""
        try:
            json.loads(preferences.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return "invalid Preferences file"
        return ""

    def _server_release_profile(self, name: str) -> None:
        profile_id = self._live_server_profile_ids.pop(str(name or ""), "")
        self._ensure_heartbeat_timer()
        client = self._live_server_clients.pop(name, None)
        shared = self._live_team_sessions.pop(name, None)
        if not profile_id or not client:
            return
        threading.Thread(target=lambda: self._release_server_lock(client, profile_id, shared), daemon=True, name="profile-unlock").start()

    @staticmethod
    def _release_server_lock(client, profile_id, shared=None):
        if shared is not None:
            shared.finish()  # while the profile is still ours
        try:
            try:
                client.stop_profile(profile_id)
            finally:
                client.unlock_profile(profile_id)
        except Exception:
            LOGGER.exception("Cannot release server profile %s", profile_id)

    def _ensure_heartbeat_timer(self) -> None:
        if self._live_server_profile_ids:
            if not self._heartbeat_timer.isActive():
                self._heartbeat_timer.start()
        elif self._heartbeat_timer.isActive():
            self._heartbeat_timer.stop()

    def _heartbeat_server_profiles(self) -> None:
        if self._heartbeat_in_flight or not self._live_server_profile_ids:
            self._ensure_heartbeat_timer()
            return
        # Each profile is renewed in its own team: the person may be looking at another one now.
        items = [(name, profile_id, self._live_server_clients.get(name)) for name, profile_id in self._live_server_profile_ids.items()]
        self._heartbeat_in_flight = True

        def worker() -> None:
            failed: List[str] = []
            for name, profile_id, client in items:
                try:
                    client.heartbeat_profile_lock(profile_id, ttl_minutes=LOCK_TTL_MINUTES)
                except Exception:
                    LOGGER.exception("Profile heartbeat failed for %s", name)
                    failed.append(name)
            self.uiCall.emit(lambda: self._on_heartbeat_finished(failed))

        threading.Thread(target=worker, daemon=True).start()

    @pyqtSlot(str)
    def runHealthCheck(self, name: str) -> None:  # noqa: N802
        if getattr(self, "operations", None) and self.operations.isReserved(name):
            self._emit_message("Profile is reserved by an operation; wait for completion")
            return
        name = str(name or "").strip()
        if not name or name in self._live_browsers:
            self._emit_message("Stop the browser before running a health check")
            return
        account = self._server_account(name) if server_enabled() and self._server_client() else next((item for item in db_get_accounts() if str(item.get("name") or "") == name), None)
        if not account:
            self._emit_message(f"Profile {name} not found")
            return
        self._emit_message(f"Running health check for {name}")

        def worker() -> None:
            browser = None
            try:
                engine = str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")
                settings = self._settings_dict(account.get(browser_settings_key(engine))) or {}
                browser = BrowserInterface(profile_name=name, proxy=self._proxy_for(account), keep_browser_open=False,
                                           browser_engine=engine, browser_settings=settings,
                                           storage_scope=account.get("_storage_scope"))

                async def inspect() -> dict:
                    await browser.start()
                    try:
                        signals = await browser.page.evaluate("""() => ({
                            userAgent: navigator.userAgent,
                            language: navigator.language,
                            languages: navigator.languages,
                            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                            hardwareConcurrency: navigator.hardwareConcurrency,
                            platform: navigator.platform,
                            screen: { width: screen.width, height: screen.height, colorDepth: screen.colorDepth },
                            webgl: (() => { const c = document.createElement('canvas'); const gl = c.getContext('webgl'); return gl ? { vendor: gl.getParameter(gl.VENDOR), renderer: gl.getParameter(gl.RENDERER) } : null; })()
                        })""")
                        if engine == "native":
                            from app.core.native.health import inspect_native_context
                            launched = browser._native_runtime.configuration
                            signals["native"] = await inspect_native_context(
                                browser.context, launched, browser.browser.version)
                            signals["native"]["mismatches"] = launched.relevant_mismatches(signals["native"]["mismatches"])
                            signals["native"]["native_patch_capabilities"] = browser._native_runtime.native_policy_capabilities
                        webrtc_candidates = await browser.page.evaluate("""async () => {
                            if (!window.RTCPeerConnection) return [];
                            const pc = new RTCPeerConnection({ iceServers: [] });
                            const candidates = [];
                            pc.createDataChannel('health');
                            pc.onicecandidate = event => { if (event.candidate) candidates.push(event.candidate.candidate); };
                            await pc.setLocalDescription(await pc.createOffer());
                            await new Promise(resolve => setTimeout(resolve, 1200));
                            pc.close();
                            return candidates;
                        }""")
                        browser_ip = await browser.page.evaluate("""async () => {
                            try {
                                const response = await fetch('https://api.ipify.org?format=json', { cache: 'no-store' });
                                const data = await response.json();
                                return String(data.ip || '');
                            } catch (_) { return ''; }
                        }""")
                        dns_ok = await browser.page.evaluate("""async () => {
                            try {
                                const response = await fetch('https://cloudflare-dns.com/dns-query?name=example.com&type=A', {
                                    headers: { Accept: 'application/dns-json' }, cache: 'no-store'
                                });
                                const data = await response.json();
                                return response.ok && Array.isArray(data.Answer) && data.Answer.length > 0;
                            } catch (_) { return false; }
                        }""")
                        geo = browser._proxy_service.fetch_country() if browser.proxy else {}
                        return {"signals": signals, "geo": geo, "webrtc_candidates": webrtc_candidates, "browser_ip": browser_ip, "dns_ok": bool(dns_ok)}
                    finally:
                        await browser.close(force=True)

                data = asyncio.run(inspect())
                signals = data.get("signals") if isinstance(data.get("signals"), dict) else {}
                geo = data.get("geo") if isinstance(data.get("geo"), dict) else {}
                webrtc_candidates = data.get("webrtc_candidates") if isinstance(data.get("webrtc_candidates"), list) else []
                browser_ip = str(data.get("browser_ip") or "")
                dns_ok = bool(data.get("dns_ok"))
                previous = account.get("health_check")
                if not isinstance(previous, dict):
                    previous = (account.get(browser_settings_key(engine)) or {}).get("health_check", {})
                fingerprint = hashlib.sha256(json.dumps({
                    "userAgent": signals.get("userAgent"), "language": signals.get("language"), "timezone": signals.get("timezone"),
                    "hardwareConcurrency": signals.get("hardwareConcurrency"), "platform": signals.get("platform"), "screen": signals.get("screen"), "webgl": signals.get("webgl"),
                }, sort_keys=True).encode("utf-8")).hexdigest()
                warnings = []
                if engine == "native":
                    warnings.extend(signals.get("native", {}).get("mismatches", []))
                configured_locale = str(settings.get("locale") or "").lower()
                if configured_locale and not str(signals.get("language") or "").lower().startswith(configured_locale.split("-")[0]):
                    warnings.append("Configured locale does not match browser language")
                configured_timezone = str(settings.get("timezone") or "")
                if configured_timezone and configured_timezone != str(signals.get("timezone") or ""):
                    warnings.append("Configured timezone does not match browser timezone")
                if browser.proxy and not geo.get("country_code"):
                    warnings.append("Proxy geo lookup failed")
                if browser.proxy and browser_ip and geo.get("ip") and browser_ip != str(geo.get("ip")):
                    warnings.append("Browser IP does not match the proxy geo IP")
                if browser.proxy and any(" typ host " in str(candidate) for candidate in webrtc_candidates):
                    warnings.append("WebRTC exposes a local host candidate")
                if not dns_ok:
                    warnings.append("DNS resolution check failed in browser")
                country = str(geo.get("country_code") or "").upper()
                timezone = str(signals.get("timezone") or "")
                locale = str(signals.get("language") or "").lower()
                timezone_regions = {"US": "America/", "CA": "America/", "GB": "Europe/London", "DE": "Europe/", "FR": "Europe/", "RU": "Europe/", "JP": "Asia/Tokyo", "AU": "Australia/"}
                expected_timezone = timezone_regions.get(country)
                if expected_timezone and not timezone.startswith(expected_timezone):
                    warnings.append("Proxy country does not match browser timezone")
                country_locales = {"RU": "ru", "DE": "de", "FR": "fr", "JP": "ja"}
                expected_locale = country_locales.get(country)
                if expected_locale and not locale.startswith(expected_locale):
                    warnings.append("Proxy country does not match browser locale")
                expected_width = int(settings.get("window_width") or settings.get("screen_width") or 0)
                expected_height = int(settings.get("window_height") or settings.get("screen_height") or 0)
                screen = signals.get("screen") if isinstance(signals.get("screen"), dict) else {}
                if expected_width and int(screen.get("width") or 0) != expected_width:
                    warnings.append("Configured viewport width does not match browser screen")
                if expected_height and int(screen.get("height") or 0) != expected_height:
                    warnings.append("Configured viewport height does not match browser screen")
                if isinstance(previous, dict) and previous.get("fingerprint") and previous.get("fingerprint") != fingerprint:
                    warnings.append("Browser fingerprint changed since the last health check")
                geo_summary = {
                    "ip": str(geo.get("ip") or ""), "country": str(geo.get("country_code") or geo.get("country") or ""),
                    "city": str(geo.get("city") or ""), "asn": str((geo.get("connection") or {}).get("asn") if isinstance(geo.get("connection"), dict) else geo.get("asn") or ""),
                }
                status = "blocked" if browser.proxy and not geo.get("country_code") else "warning" if warnings else "ready"
                history = previous.get("history") if isinstance(previous, dict) and isinstance(previous.get("history"), list) else []
                snapshot = {"checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "fingerprint": fingerprint, "status": status}
                report = {"checked_at": snapshot["checked_at"], "status": status, "warnings": warnings, "geo": geo_summary, "browser_ip": browser_ip, "dns_ok": dns_ok, "signals": signals, "webrtc_candidates": webrtc_candidates, "fingerprint": fingerprint, "history": (history + [snapshot])[-10:]}
                self._persist_health_report(name, account, engine, report)
                status = "ready" if not warnings else f"warning: {'; '.join(warnings)}"
                self._emit_message(f"Health check {name}: {status.capitalize()}")
            except Exception as exc:
                LOGGER.exception("Health check failed for %s", name)
                failure = {
                    "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "status": "blocked",
                    "warnings": [f"Health check could not start: {exc}"],
                    "geo": {},
                    "browser_ip": "",
                    "signals": {},
                    "webrtc_candidates": [],
                    "fingerprint": "",
                }
                try:
                    self._persist_health_report(name, account, str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox"), failure)
                except Exception:
                    LOGGER.exception("Cannot persist failed health check for %s", name)
                self._emit_message(f"Health check failed for {name}: {exc}")
            finally:
                self.uiCall.emit(self.refresh)

        threading.Thread(target=worker, daemon=True).start()

    def _persist_health_report(self, name: str, account: Dict[str, Any], engine: str, report: Dict[str, Any]) -> None:
        if server_enabled() and self._server_client():
            remote = self._server_account(name)
            if remote:
                key = browser_settings_key(engine)
                remote_settings = dict(remote.get(key) or {})
                remote_settings["health_check"] = report
                self._server_client().update_profile(str(remote.get("id") or ""), {"settings": remote_settings})
            return
        db_update_account(name, {"health_check": report})

    def _on_heartbeat_finished(self, failed: List[str]) -> None:
        self._heartbeat_in_flight = False
        if failed:
            self._emit_message("The team server has not confirmed that these profiles are yours. A colleague may open them: " + ", ".join(failed))
        self._ensure_heartbeat_timer()
        self.refresh()

    @pyqtSlot(str)
    def stopProfile(self, name: str) -> None:  # noqa: N802
        name = str(name or "").strip()
        if name in self._start_waiting:
            self._start_waiting.remove(name)
            self._start_total -= 1
            self._render_accounts()
            return
        if name in self._pending_starts:
            self._pending_starts[name].set()
            return
        stopped = self._browser_stops.get(name)
        if stopped is not None:
            stopped.set()
            self._render_accounts()
            self._emit_message(f"Stopping browser for {name}")

    @pyqtSlot(str)
    def forceUnlockProfile(self, name: str) -> None:  # noqa: N802
        if not self._ensure_allowed("operator"):
            return
        name = str(name or "").strip()
        acc = self._cached_account(name)
        if not server_enabled() or not acc or not acc.get("id"):
            self._emit_message("Server profile not found; refresh the profile list")
            return
        profile_id = str(acc["id"])
        def work(client):
            if client is None:
                raise ValueError("Switch back to the cloud workspace")
            client.unlock_profile(profile_id)
            return f"Profile {name} unlocked"
        self._mutate(work, [name])

    @pyqtSlot(str, str)
    def setStage(self, name: str, stage: str) -> None:  # noqa: N802
        if server_enabled() and not self._ensure_allowed("manager"):
            return
        client = self._server_client()
        if server_enabled() and client:
            acc = self._server_account(str(name))
            if not acc:
                return
            try:
                client.update_profile(str(acc.get("id") or ""), {"group_name": str(stage or "").strip() or "Default"})
                self.refresh()
            except Exception as exc:
                self._emit_message(f"Cannot update server profile: {exc}")
            return
        try:
            db_update_account(str(name), {"stage": str(stage or "")})
            self.refresh()
        except Exception as exc:
            self._emit_message(f"Cannot update profile: {exc}")
