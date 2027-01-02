"""Dashboard bridge for QML."""

from __future__ import annotations

import json
import time

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.core.proxy_utils import proxy_display_address
from app.storage import profile_history
from app.storage.db import profile_storage_to_read, db_get_accounts, db_get_scenarios, db_get_setting
from app.core import proxy_failure
from app.services.ai_agent.templates import DEMO_SCENARIO_NAME, OLD_DEMO_NAME
from app.services.server_client import ServerClient, ServerClientError, server_enabled, get_server_session
from app.ui.bridge.models import DictListModel
from app.ui.bridge.background import BackgroundRead
from app.ui.bridge.shared_ip import DAYS, SharedIpBridge
from app.ui.dashboard_data import build_dashboard_metrics
from app.ui.team_words import activity, people_of


class DashboardBridge(QObject):
    changed = pyqtSignal()

    def __init__(self, profiles_bridge=None, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._profiles_bridge = profiles_bridge
        self._app_state = app_state
        self._activity = DictListModel(["type", "title", "desc", "meta", "accent"], parent=self)
        self._running = DictListModel(["name", "browser", "proxy", "uptime", "color"], parent=self)
        self._operator = DictListModel(["type", "title", "desc", "meta", "accent", "seconds"], parent=self)
        self._issues = DictListModel(["type", "title", "desc", "meta", "accent"], parent=self)
        self._metrics = {}
        self._last_snapshot = None
        self._snapshot_session = None
        self._read = BackgroundRead(self, self._accept_refresh, lambda error: app_state.notify("Dashboard: " + error) if app_state else None)
        if app_state is not None:
            app_state.refreshRequested.connect(self.refresh)
            app_state.cloudChanged.connect(self.refresh)
            app_state.currentPageChanged.connect(self._refresh_if_visible)
        if profiles_bridge is not None:
            profiles_bridge.countsChanged.connect(self._refresh_if_visible)
            profiles_bridge.modelChanged.connect(self._render_cached)
            if getattr(profiles_bridge, "operations", None):
                profiles_bridge.operations.changed.connect(self._render_cached)
        self.refresh()

    @pyqtProperty(QObject, constant=True)
    def activityModel(self) -> QObject:  # noqa: N802
        return self._activity

    @pyqtProperty(QObject, constant=True)
    def runningModel(self) -> QObject:  # noqa: N802
        return self._running

    @pyqtProperty(QObject, constant=True)
    def operatorModel(self) -> QObject:  # noqa: N802
        return self._operator

    @pyqtProperty(QObject, constant=True)
    def issuesModel(self) -> QObject:  # noqa: N802
        return self._issues

    @pyqtProperty(int, notify=changed)
    def profiles(self) -> int:
        return int(self._metrics.get("profiles", 0))

    @pyqtProperty(int, notify=changed)
    def running(self) -> int:
        return int(self._metrics.get("running", 0))

    @pyqtProperty(int, notify=changed)
    def scenarios(self) -> int:
        return int(self._metrics.get("scenarios", 0))

    @pyqtProperty(bool, notify=changed)
    def automated(self) -> bool:
        """There is a scenario besides the built-in example."""
        return bool(self._metrics.get("own_scenarios", 0))

    @pyqtProperty(int, notify=changed)
    def proxies(self) -> int:
        return int(self._metrics.get("proxy_total", 0))

    @pyqtProperty(int, notify=changed)
    def locked(self) -> int:
        return int(self._metrics.get("locked", 0))

    @pyqtProperty(int, notify=changed)
    def failedRuns(self) -> int:  # noqa: N802
        return int(self._metrics.get("failed_runs", 0))

    @pyqtProperty(int, notify=changed)
    def failedProxies(self) -> int:  # noqa: N802
        return int(self._metrics.get("failed_proxies", 0))

    @pyqtProperty(str, notify=changed)
    def operatorSummary(self) -> str:  # noqa: N802
        if self._app_state is not None and getattr(self._app_state, "cloudEnabled", False):
            team = getattr(self._app_state, "cloudTeamName", "") or "No team"
            role = getattr(self._app_state, "cloudRole", "") or "no role"
            return f"{team} / {role}"
        return "Local workspace"

    def _refresh_if_visible(self):
        if self._app_state is None or self._app_state.currentPage == "Dashboard":
            self.refresh()

    @pyqtSlot()
    def refresh(self) -> None:
        self._read.submit(self._fetch_refresh)

    def _fetch_refresh(self, session):
        proxy_pools = {}
        try:
            proxy_pools = json.loads(db_get_setting("proxy_pools") or "{}")
        except Exception:
            proxy_pools = {}
        accounts = db_get_accounts()
        scenarios = db_get_scenarios()
        scenario_runs = []
        audit_rows = []
        if session.enabled:
            try:
                client = ServerClient(session)
                if client.configured:
                    accounts = self._profiles_bridge._server_accounts(client) if self._profiles_bridge is not None and hasattr(self._profiles_bridge, "_server_accounts") else []
                    scenarios = client.scenarios()
                    scenario_runs = client.scenario_runs(limit=30)
                    try:
                        audit_rows = client.audit_log(limit=20)
                        self._people = people_of(client.team_members()) if audit_rows else {}
                    except ServerClientError:
                        audit_rows = []
                    proxy_pools = {}
                    for proxy in client.proxies():
                        group = str(proxy.get("group_name") or "Default")
                        proxy_pools.setdefault(group, {"proxies": []})["proxies"].append(proxy)
            except Exception:
                accounts = []
                scenarios = []
                scenario_runs = []
                audit_rows = []
                proxy_pools = {}
        self._shared = self._shared_addresses(accounts)
        return accounts, scenarios, proxy_pools, scenario_runs, audit_rows

    @staticmethod
    def _shared_addresses(accounts) -> list[dict]:
        folders = {}
        for account in accounts:
            name = str(account.get("name") or "")
            try:
                folders[name] = profile_storage_to_read(name, account.get("_storage_scope"))
            except (OSError, ValueError):
                continue
        allowed = set(SharedIpBridge._allowed())
        return [row for row in profile_history.shared(folders, int(time.time()) - DAYS * 86400) if row["ip"] not in allowed]

    def _accept_refresh(self, result):
        self._snapshot_session = get_server_session()
        self._apply_refresh(result)

    def _render_cached(self):
        if self._last_snapshot is not None and self._snapshot_session == get_server_session():
            self._apply_refresh(self._last_snapshot)

    def _apply_refresh(self, result):
        self._last_snapshot = result
        accounts, scenarios, proxy_pools, scenario_runs, audit_rows = result
        operations = getattr(self._profiles_bridge, "operations", None)
        workspace = operations._workspace() if operations else ""
        jobs = [j for j in operations.queue.snapshot() if j.get("workspace") == workspace] if operations else []
        if not server_enabled():
            scenario_runs = [{**job, "scenario_name": job["scenario"], "profile_name": job["profile"],
                              "duration_ms": int(max(0, (job.get("finished") or job.get("started") or 0) - (job.get("started") or 0)) * 1000)}
                             for job in reversed(jobs)][:30]
        live = self._profiles_bridge.live_browsers() if self._profiles_bridge is not None else {}
        self._metrics = build_dashboard_metrics(accounts, scenarios, proxy_pools, live)
        self._metrics["own_scenarios"] = sum((item.get("name") if isinstance(item, dict) else getattr(item, "name", "")) not in (DEMO_SCENARIO_NAME, OLD_DEMO_NAME) for item in scenarios)
        self._metrics.update(self._operator_metrics(accounts, proxy_pools, scenario_runs))
        self._activity.set_rows(self._activity_rows(audit_rows, scenario_runs))
        rows = []
        for name, browser in live.items():
            rows.append({"name": name, "browser": getattr(browser, "browser_engine", "Camoufox"), "proxy": proxy_display_address(getattr(browser, "proxy", "")), "uptime": "live", "color": "#3f714a"})
        active = {row["name"] for row in rows}
        for job in jobs:
            if job["status"] == "running" and job["profile"] not in active:
                active.add(job["profile"])
                rows.append({"name": job["profile"], "browser": "Scenario", "proxy": "", "uptime": "running", "color": "#3f714a"})
        recorder = getattr(self._profiles_bridge, "recorder", None)
        if recorder and recorder.active and recorder.profileName not in active:
            active.add(recorder.profileName)
            rows.append({"name": recorder.profileName, "browser": "Recorder", "proxy": "", "uptime": "recording", "color": "#3f714a"})
        self._metrics["running"] = len(active)
        self._running.set_rows(rows)
        self._operator.set_rows(self._operator_rows(accounts, scenario_runs))
        self._issues.set_rows(self._issue_rows(accounts, proxy_pools, scenario_runs))
        self.changed.emit()

    @staticmethod
    def _operator_metrics(accounts, proxy_pools, scenario_runs) -> dict:
        locked = sum(1 for acc in accounts if acc.get("lock_user_email"))
        failed_runs = sum(1 for run in scenario_runs if str(run.get("status") or "").lower() == "failed")
        failed_proxies = 0
        for pool in proxy_pools.values():
            proxies = pool.get("proxies", []) if isinstance(pool, dict) else []
            for proxy in proxies:
                status = str(proxy.get("status") or "").lower() if isinstance(proxy, dict) else ""
                check = proxy.get("last_check") if isinstance(proxy, dict) else {}
                check_status = str(check.get("status") or "").lower() if isinstance(check, dict) else ""
                if status == "failed" or check_status in {"fail", "failed"}:
                    failed_proxies += 1
        return {"locked": locked, "failed_runs": failed_runs, "failed_proxies": failed_proxies}

    def _operator_rows(self, accounts, scenario_runs) -> list[dict]:
        rows = []
        for acc in accounts:
            if acc.get("lock_user_email"):
                rows.append({
                    "type": "lock",
                    "title": str(acc.get("name") or "Profile"),
                    "desc": "Locked by " + str(acc.get("lock_user_email") or "teammate"),
                    "meta": "",
                    "seconds": "",
                    "accent": "#94671c",
                })
        for run in scenario_runs[:8]:
            status = str(run.get("status") or "").lower()
            rows.append({
                "type": "run",
                "title": str(run.get("scenario_name") or "Scenario"),
                "desc": f"{(status or 'running').capitalize()} \u00b7 {run.get('profile_name') or 'profile'}",
                "meta": "",
                "seconds": self._duration(run),
                "accent": "#3f714a" if status == "success" else "#b33d47" if status == "failed" else "#94671c",
            })
        return rows[:14]

    def _issue_rows(self, accounts, proxy_pools, scenario_runs) -> list[dict]:
        rows = [{"type": "address", "title": f"One IP for {len(row['names'])} profiles", "desc": ", ".join(row["names"][:8]), "meta": row["exit"], "accent": "#b33d47"}
                for row in getattr(self, "_shared", [])[:4]]
        for run in scenario_runs:
            if str(run.get("status") or "").lower() == "failed":
                rows.append({
                    "type": "scenario",
                    "title": str(run.get("scenario_name") or "Failed scenario"),
                    "desc": str(run.get("error") or "Scenario failed"),
                    "meta": str(run.get("profile_name") or ""),
                    "accent": "#b33d47",
                })
        for pool_name, pool in proxy_pools.items():
            for proxy in pool.get("proxies", []) if isinstance(pool, dict) else []:
                if not isinstance(proxy, dict):
                    continue
                status = str(proxy.get("status") or "").lower()
                check = proxy.get("last_check") if isinstance(proxy.get("last_check"), dict) else {}
                check_status = str(check.get("status") or "").lower()
                if status == "failed" or check_status in {"fail", "failed"}:
                    rows.append({
                        "type": "proxy",
                        "title": str(proxy.get("name") or proxy_display_address(proxy.get("value") or "")),
                        "desc": proxy_failure.reason(str(check.get("error") or "")) or "Proxy check failed",
                        "meta": str(pool_name),
                        "accent": "#b33d47",
                    })
        return rows[:12]

    def _activity_rows(self, audit_rows, scenario_runs) -> list[dict]:
        rows = []
        accounts = self._last_snapshot[0] if self._last_snapshot else []
        names = {str(account.get("id") or ""): str(account.get("name") or "") for account in accounts}
        for row in activity(audit_rows[:10], getattr(self, "_people", {}), names):
            rows.append({
                "type": "info",
                "title": row["action"][:1].upper() + row["action"][1:],
                "desc": " \u00b7 ".join(part for part in (row["who"], row["subject"]) if part),
                "meta": row["time"],
                "accent": "#6f7a68",
            })
        return rows

    @staticmethod
    def _duration(run: dict) -> str:
        ms = int(run.get("duration_ms") or 0)
        if ms >= 1000:
            return f"{ms / 1000:.1f}"
        return "0.1" if ms > 0 else ""  # the line below the name tells that it is running
