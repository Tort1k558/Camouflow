"""Local API: its settings for QML and the calls it offers to scripts."""

from __future__ import annotations

import logging
import secrets
import socket
import time
from concurrent.futures import Future
from typing import Any, Callable, Dict

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication

from app.core.extensions import ENGINE_NAMES
from app.services.local_api import ApiError, LocalApi
from app.services.mcp_server import LEVELS, McpServer
from app.services.server_client import get_server_session
from app.core.proxy_failure import reason
from app.core.proxy_utils import proxy_display_address
from app.services import profile_bulk
from app.services.profile_trash import make_room
from app.services.proxy_policy import account_proxy
from app.storage.db import db_add_account, db_get_accounts, db_get_browser_engine, db_get_setting, db_set_settings, db_update_account
from app.version import APP_VERSION

LOGGER = logging.getLogger(__name__)
DEFAULT_PORT = 36120
OPEN_SECONDS = 150
CLOSE_SECONDS = 40


def _own_port() -> int:
    """A site can tell an open port of this computer from a closed one. One port for everybody would name the program."""
    for _ in range(20):
        port = 20000 + secrets.randbelow(29000)  # below the ports that Windows gives out by itself
        if port == DEFAULT_PORT:
            continue
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    return DEFAULT_PORT


def _engine(account: Dict[str, Any]) -> str:
    return str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")


def _text(arguments: Dict[str, Any], key: str) -> str:
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, f'"{key}" is required and must be text')
    return value.strip()


class ApiBridge(QObject):
    changed = pyqtSignal()
    _call = pyqtSignal(object, object)

    def __init__(self, profiles, scenarios, operations, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._profiles, self._scenarios, self._operations, self._app_state = profiles, scenarios, operations, app_state
        self._error = ""
        self._failures: Dict[str, str] = {}
        self._call.connect(self._execute)
        profiles.message.connect(self._remember_failure)
        self._mcp = McpServer({"profiles": lambda arguments: self._on_main(self._list_profiles), "open": self._open_profile, "close": self._close_profile,
                               "scenarios": lambda arguments: self._on_main(self._list_scenarios), "runs": self._list_runs, "run": lambda arguments: self._on_main(lambda: self._run(arguments)),
                               "create": lambda arguments: self._on_main(lambda: self._create_profile(arguments)), "change": lambda arguments: self._on_main(lambda: self._change_profile(arguments)),
                               "delete": self._delete_profile, "check_proxy": self._check_proxy, "proxy_groups": lambda arguments: self._on_main(self._proxy_groups)},
                              lambda name: self._on_main(lambda: self._ready_browser(name)), lambda: self.agentLevel)
        self._api = LocalApi({
            ("POST", "/mcp"): self._mcp.answer,
            ("GET", "/v1/status"): lambda arguments: {"application": "CamouFlow", "version": APP_VERSION},
            ("GET", "/v1/profiles"): lambda arguments: self._on_main(self._list_profiles),
            ("POST", "/v1/profiles"): lambda arguments: self._on_main(lambda: self._create_profile(arguments)),
            ("POST", "/v1/profiles/open"): self._open_profile,
            ("POST", "/v1/profiles/close"): self._close_profile,
            ("GET", "/v1/scenarios"): lambda arguments: self._on_main(self._list_scenarios),
            ("GET", "/v1/runs"): self._list_runs,
            ("POST", "/v1/runs"): lambda arguments: self._on_main(lambda: self._run(arguments)),
        }, lambda: str(db_get_setting("local_api_key") or ""), lambda: str(db_get_setting("local_agent_key") or ""))
        if self.enabled:
            self._start()

    # Settings

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return str(db_get_setting("local_api_enabled") or "") == "true"

    @pyqtProperty(int, notify=changed)
    def port(self) -> int:
        try:
            port = int(db_get_setting("local_api_port") or DEFAULT_PORT)
        except ValueError:
            return DEFAULT_PORT
        return port if 1024 <= port <= 65535 else DEFAULT_PORT

    @pyqtProperty(str, notify=changed)
    def address(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty(str, notify=changed)
    def agentLevel(self) -> str:  # noqa: N802
        level = str(db_get_setting("local_agent_level") or "act")
        return level if level in LEVELS else "read"

    @pyqtSlot(str)
    def setAgentLevel(self, level: str) -> None:  # noqa: N802
        """Works at once, also for agents that are already connected."""
        if level in LEVELS:
            db_set_settings({"local_agent_level": level})
            self.changed.emit()

    def _start(self) -> None:
        self._error = ""
        try:
            self._api.start(self.port)
        except OSError:
            self._error = f"Port {self.port} is used by another program. Choose a different one."
            LOGGER.warning("Local API did not start: port %d is busy", self.port)

    @pyqtSlot(bool)
    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        values = {"local_api_enabled": "true" if enabled else "false"}
        if enabled and not db_get_setting("local_api_key"):
            values["local_api_key"] = secrets.token_urlsafe(32)
            if not db_get_setting("local_api_port"):  # the first time; scripts of those who have used it know their port
                values["local_api_port"] = str(_own_port())
        db_set_settings(values)
        if enabled:
            self._start()
        else:
            self._api.stop()
            self._error = ""
        self.changed.emit()

    @pyqtSlot(str)
    def setPort(self, text: str) -> None:  # noqa: N802
        text = str(text or "").strip()
        if not text.isdecimal() or not 1024 <= int(text) <= 65535:
            self._error = "The port must be a number from 1024 to 65535"
        elif int(text) != self.port or self._error:
            db_set_settings({"local_api_port": text})
            self._error = ""
            if self.enabled:
                self._start()
        self.changed.emit()

    @pyqtSlot()
    def newKey(self) -> None:  # noqa: N802
        """The previous key stops working at once."""
        db_set_settings({"local_api_key": secrets.token_urlsafe(32), "local_agent_key": ""})
        self.copyKey()

    @pyqtSlot()
    def copyKey(self) -> None:  # noqa: N802
        QGuiApplication.clipboard().setText(str(db_get_setting("local_api_key") or ""))
        if self._app_state is not None:
            self._app_state.notify("The API key is copied")

    @pyqtSlot()
    def copyAgentSetup(self) -> None:  # noqa: N802
        """The settings most agents accept: Claude Code, Cursor, Windsurf, VS Code."""
        import json

        if not db_get_setting("local_agent_key"):
            db_set_settings({"local_agent_key": "agent-" + secrets.token_urlsafe(32)})
        setup = {"mcpServers": {"camouflow": {"type": "http", "url": f"http://127.0.0.1:{self.port}/mcp", "headers": {"Authorization": "Bearer " + str(db_get_setting("local_agent_key") or "")}}}}
        QGuiApplication.clipboard().setText(json.dumps(setup, indent=2))
        if self._app_state is not None:
            self._app_state.notify("Agent settings are copied. They contain your key")

    def shutdown(self) -> None:
        self._api.stop()

    # Calls. Requests arrive on server threads; everything touching the application runs on the main one.

    @pyqtSlot(object, object)
    def _execute(self, work: Callable[[], Any], future: Future) -> None:
        if future.set_running_or_notify_cancel():
            try:
                future.set_result(work())
            except BaseException as error:
                future.set_exception(error)

    def _on_main(self, work: Callable[[], Any]) -> Any:
        future: Future = Future()
        self._call.emit(work, future)
        try:
            return future.result(timeout=20)
        except TimeoutError:
            future.cancel()
            raise ApiError(503, "The application is busy, try again") from None

    def _local(self) -> None:
        if get_server_session().enabled:
            raise ApiError(409, "The API works in the local workspace; the application is connected to a team")

    def _remember_failure(self, text: str) -> None:
        if text.startswith("Cannot start ") and ": " in text:
            name, _, reason = text[len("Cannot start "):].partition(": ")
            self._failures[name] = reason

    def _account(self, name: str) -> Dict[str, Any]:
        self._local()
        account = next((row for row in db_get_accounts() if row["name"] == name), None)
        if account is None:
            raise ApiError(404, "There is no such profile")
        return account

    def _list_profiles(self) -> Dict[str, Any]:
        self._local()
        return {"profiles": [{"name": row["name"], "browser": _engine(row), "tag": str(row.get("stage") or ""),
                              "proxy": proxy_display_address(account_proxy(row)) if account_proxy(row) else "", "open": row["name"] in self._profiles._live_browsers} for row in db_get_accounts()]}

    def _create_profile(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        self._local()
        name, engine = _text(arguments, "name"), str(arguments.get("browser") or db_get_browser_engine())
        if engine not in ENGINE_NAMES:
            raise ApiError(400, '"browser" must be one of: ' + ", ".join(ENGINE_NAMES))
        account = {"name": name, "stage": str(arguments.get("tag") or ""), "_browser_engine": engine}
        if arguments.get("proxy"):
            proxy = self._profiles._parse_proxy_value(str(arguments["proxy"]))
            if not proxy:
                raise ApiError(400, "The proxy is not recognized")
            account.update(proxy)
        if any(row["name"].lower() == name.lower() for row in db_get_accounts()):
            raise ApiError(409, "A profile with this name already exists")
        try:
            make_room(name)
            db_add_account(account)
        except ValueError as error:
            raise ApiError(400, str(error)) from error
        self._profiles.refresh()
        return {"name": name, "browser": engine}

    def _change_profile(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        name = str(self._account(_text(arguments, "name"))["name"])
        updates = {key: str(arguments[field]).strip() for field, key in (("tag", "stage"), ("note", "_notes")) if field in arguments}
        proxy, group = str(arguments.get("proxy") or "").strip(), str(arguments.get("proxy_group") or "").strip()
        asked = "proxy" in arguments or "proxy_group" in arguments
        if not updates and not asked:
            raise ApiError(400, "Give a tag, a note, a proxy or a proxy group")
        if len(updates.get("stage", "")) > 80 or len(updates.get("_notes", "")) > 5000:
            raise ApiError(400, "The text is too long")
        if asked:
            self._change_proxy(name, proxy, group)
        if updates:
            db_update_account(name, updates)
        self._profiles.refresh()
        result = {"name": name, "changed": sorted(field for field in ("tag", "note") if field in arguments) + (["proxy"] if asked else [])}
        if asked:
            result["proxy"] = proxy_display_address(account_proxy(self._account(name)))
        return result

    def _change_proxy(self, name: str, proxy: str, group: str) -> None:
        if bool(proxy) == bool(group):
            # Without a proxy sites see the address of the person: an agent cannot decide that.
            raise ApiError(400, "Give a proxy or a proxy group. Only a person can remove the proxy of a profile" if not proxy else "Give a proxy or a proxy group, not both")
        if name in self._profiles._live_browsers or name in self._profiles._pending_starts or self._operations.isReserved(name):
            raise ApiError(409, "The profile is in use. Close it first")
        fields = self._profiles._parse_proxy_value(proxy) if proxy else {}
        if proxy and not fields:
            raise ApiError(400, "The proxy is not recognized")
        try:
            if proxy:
                profile_bulk.set_proxy(name, fields)
            else:
                profile_bulk.set_proxies([name], group, self._profiles._parse_proxy_value, another=True)
        except ValueError as error:
            raise ApiError(409, str(error)) from error

    def _proxy_groups(self) -> Dict[str, Any]:
        self._local()
        return {"groups": profile_bulk.groups(self._profiles._parse_proxy_value)}

    def _check_proxy(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """On the thread of the request: the answer of a proxy can take seconds."""
        from app.services.proxy_health import probe_proxy_endpoint

        name = _text(arguments, "name")
        value = account_proxy(self._on_main(lambda: self._account(name)))
        if not value:
            return {"name": name, "proxy": "", "works": False, "reason": "The profile has no proxy: sites see the address of this computer"}
        works, took, error, found = probe_proxy_endpoint(value, timeout_s=8.0)
        result = {"name": name, "proxy": proxy_display_address(value), "works": bool(works)}
        if works:
            result.update(country=str(found.get("country_code") or found.get("country") or ""), address=str(found.get("ip") or ""), ms=took)
            kind = {"hosting": "data center", "isp": "home or mobile"}.get(str(found.get("network") or ""))
            return {**result, "network": kind, "provider": str(found.get("owner") or "")} if kind else result
        return {**result, "reason": reason(error) or "No connection"}

    def _delete_profile(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        name = _text(arguments, "name")

        def begin() -> None:
            self._account(name)
            if name in self._profiles._live_browsers or name in self._profiles._pending_starts or self._operations.isReserved(name):
                raise ApiError(409, "The profile is in use. Close it first")
            if self._profiles.busy:
                raise ApiError(409, "The application is busy, try again")
            self._profiles.deleteProfile(name)

        self._on_main(begin)
        deadline = time.monotonic() + CLOSE_SECONDS
        while self._on_main(lambda: any(row["name"] == name for row in db_get_accounts())):
            if time.monotonic() > deadline:
                raise ApiError(504, "The profile was not deleted")
            time.sleep(0.1)
        return {"name": name, "deleted": True, "note": "A person can restore it for 30 days in Deleted profiles"}

    def _open_profile(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        name = _text(arguments, "name")
        hidden = arguments.get("hidden", False)
        if not isinstance(hidden, bool):
            raise ApiError(400, '"hidden" must be true or false')

        def begin() -> str:
            engine = _engine(self._account(name))
            if name in self._profiles._live_browsers or name in self._profiles._pending_starts:
                return engine
            if self._operations.isReserved(name):
                raise ApiError(409, "The profile is used by a run or another operation")
            self._failures.pop(name, None)
            self._profiles.automation_requests[name] = hidden
            self._profiles.startProfile(name)
            if name not in self._profiles._pending_starts:
                self._profiles.automation_requests.pop(name, None)
                raise ApiError(409, "The profile cannot be opened now")
            return engine

        def look() -> Any:
            browser = self._profiles._live_browsers.get(name)
            return browser, name in self._profiles._pending_starts, self._failures.get(name)

        engine = self._on_main(begin)
        deadline = time.monotonic() + OPEN_SECONDS
        while time.monotonic() < deadline:
            browser, pending, failure = self._on_main(look)
            if browser is not None and browser.ready:
                result = {"name": name, "browser": engine, "cdp": browser.automation_url or None}
                if not browser.automation_url:
                    result["note"] = ("Camoufox is a Firefox and has no CDP address; run a scenario instead" if engine == "camoufox"
                                      else "The profile was opened without the API; close it and open it again to get an address")
                return result
            if browser is None and not pending:
                raise ApiError(502, "The browser did not start: " + (failure or "it was closed"))
            time.sleep(0.15)
        raise ApiError(504, "The browser is still starting")

    def _ready_browser(self, name: str) -> Any:
        self._account(name)
        browser = self._profiles._live_browsers.get(name)
        return browser if browser is not None and browser.ready else None

    def _close_profile(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        name = _text(arguments, "name")

        def busy() -> bool:
            return name in self._profiles._live_browsers or name in self._profiles._pending_starts

        def begin() -> bool:
            self._account(name)
            was_open = busy()
            self._profiles.stopProfile(name)
            return was_open

        was_open = self._on_main(begin)
        deadline = time.monotonic() + CLOSE_SECONDS
        while self._on_main(busy):
            if time.monotonic() > deadline:
                raise ApiError(504, "The browser is still closing")
            time.sleep(0.15)
        return {"name": name, "closed": was_open}

    def _list_scenarios(self) -> Dict[str, Any]:
        self._local()
        return {"scenarios": [{"name": row.name, "description": row.description or ""} for row in self._scenarios._list_scenarios()]}

    @staticmethod
    def _run_row(job: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": job["id"], "scenario": job.get("scenario", ""), "profile": job.get("profile", ""), "status": job.get("status", ""),
                "started": job.get("started") or None, "finished": job.get("finished") or None, "error": job.get("error") or ""}

    def _list_runs(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        def read() -> Any:
            self._local()
            workspace = self._operations._workspace()
            return [job for job in self._operations.queue.snapshot() if job.get("workspace") == workspace]

        jobs = self._on_main(read)
        if arguments.get("id"):
            jobs = [job for job in jobs if job["id"] == arguments["id"]]
            if not jobs:
                raise ApiError(404, "There is no such run")
        return {"runs": [self._run_row(job) for job in jobs]}

    def _run(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        scenario, names = _text(arguments, "scenario"), arguments.get("profiles")
        if not isinstance(names, list) or not names or not all(isinstance(name, str) and name.strip() and "\n" not in name for name in names):
            raise ApiError(400, '"profiles" must be a list of profile names')
        for name in names:
            self._account(name)
        if self._scenarios._get_scenario(scenario) is None:
            raise ApiError(404, "There is no such scenario")
        queue, before = self._operations.queue, {job["id"] for job in self._operations.queue.snapshot()}
        approval = self._operations._pending_python
        accepted = self._operations.runNow("\n".join(names), scenario, "unchanged", "")
        if self._operations._pending_python is not approval:
            raise ApiError(409, "This scenario needs approval: it runs Python code or takes data from this computer. Approve it once in the application window, then repeat the call")
        if not accepted:
            raise ApiError(400, str(getattr(self._app_state, "_message", "") or "The scenario was not started"))
        return {"runs": [self._run_row(job) for job in queue.snapshot() if job["id"] not in before]}
