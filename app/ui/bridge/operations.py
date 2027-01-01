"""Desktop execution queue, result inspection and local workspace operations."""

from __future__ import annotations

import os
import asyncio
import copy
import json
import random
import logging
import threading
import time
import uuid
from functools import lru_cache
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QThread, QObject, QTimer, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices, QGuiApplication

from app.services import site_visits
from app.services.cloud_sync import CloudWorkspaceSync
from app.services.profile_backup import export_profile, restore_profile
from app.services.proxy_policy import account_proxy, choose_proxy
from app.services.run_history import RunHistory
from app.services.run_queue import RunQueue, TERMINAL
from app.services.scenario_engine import ScenarioExecutor
from app.services.scenario_debug import ScenarioDebugSession
from app.ui.scenario_debugger_window import ScenarioDebuggerWindow
from app.services.server_client import ServerClient, get_server_session, role_allows
from app.storage import db
from app.services import internet, launch_results, repeats, run_results, table_view, workbook
from app.ui.bridge.models import DictListModel


LOGGER = logging.getLogger(__name__)
OFFLINE = "Waits for the internet of this computer"


@lru_cache(maxsize=20_000)
def _folder_in(root: str, name: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.join(root, db.profile_dir_for_email(name).name)))


def _folder(name) -> str:
    """The profile folder as text; different names can share one. Asked for every row of the list at every change."""
    return _folder_in(str(db.PROFILES_DIR), str(name))


def _job_again(job):
    """The same run once more, in its place of the same launch."""
    return {k: job[k] for k in ("profile", "profile_id", "scenario", "workspace", "steps", "description", "policy", "pool", "library", "inputs", "debug", "hidden", "batch_id", "batch_row", "batch_size", "launch_id", "launched", "launch_item", "launch_place") if k in job}


class OperationsBridge(QObject):
    pythonApprovalRequested = pyqtSignal(str)
    selectorRepairApprovalRequested = pyqtSignal(str)
    changed = pyqtSignal()
    message = pyqtSignal(str)
    uiCall = pyqtSignal(object)
    tableReady = pyqtSignal("QVariantMap")
    repeatFailed = pyqtSignal(str, str, str)
    _connection = internet.Watch()  # the answers of finished runs are shared with it
    answerChanged = pyqtSignal(str, str, str)  # a repeating task: its scenario, the profile and the new answer

    def __init__(self, profiles, scenarios, state, parent=None):
        super().__init__(parent)
        self.profiles, self.scenarios, self.state = profiles, scenarios, state
        self._model = DictListModel(["id", "scenario", "profile", "status", "due", "error", "artifacts", "duration", "files", "launch_item"], parent=self)
        self._history_model = DictListModel(["id", "scenario", "profile", "status", "started", "finished", "duration", "error", "artifacts", "files", "launch_item"], parent=self)
        self._run_query = ""
        self._run_status = ""
        self._debug_windows = {}
        self._debug_enabled = str(db.db_get_setting("general_debug_mode") or "").lower() in {"true", "1"}
        self._busy = False
        self._pending_python = None
        self._pending_selector_repair = None
        self._selector_repair = None
        self._editor_drafts_present = False
        self._preview = ""
        self._plan = None
        self._selected = ""
        self._details = ""
        self._selection_workspace = self._workspace()
        self._selection = []
        self._reserved = set()
        self._reservation_labels = {}
        self._reservation_lock = threading.RLock()
        self._proxy_lock = threading.Lock()
        self.uiCall.connect(self._invoke)
        state.cloudChanged.connect(self._check_selection_workspace)
        self.history = RunHistory(db.SETTINGS_DIR / "run-history.json")
        self.queue = RunQueue(
            db.SETTINGS_DIR / "run-queue.json",
            self._run_job,
            lambda: self.uiCall.emit(self.refresh),
            self._job_finished,
            lambda jobs: self.history.record_many(jobs),
        )
        try:
            self.repeating = repeats.Repeats(db.SETTINGS_DIR / "repeats.json")
        except (OSError, ValueError):  # a damaged list must not stop the program
            LOGGER.warning("The list of repeating tasks could not be read", exc_info=True)
            self.repeating = repeats.Repeats(db.SETTINGS_DIR / "repeats-new.json")
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick_repeating)
        self.timer.timeout.connect(self._tick_queue)
        self.timer.start()
        self.refresh()

    def _job_finished(self, job):
        if job.get("repeat_id") and job.get("status") in ("success", "failed") and not internet.is_near(job.get("inputs"), job.get("steps")) and internet.lost():
            # The computer is offline: what was seen is not about the site. This is the thread of the run.
            repeat_id = str(job["repeat_id"])
            self.uiCall.emit(lambda: self._try_again(repeat_id))
            for old in self.history.record(job) or []:
                repeats.discard(old)
            return
        if job.get("repeat_id") and job.get("status") == "failed":
            failed = str(job["repeat_id"]), repeats.who(job), str(job.get("error") or "")
            self.uiCall.emit(lambda: self._keep_failure(*failed))
        try:
            news = repeats.keep(job)
            if news:
                repeat_id, text = str(job["repeat_id"]), repeats.told(job, news)
                self.uiCall.emit(lambda: self._keep_news(repeat_id, text))  # this is the thread of the run
                self.answerChanged.emit(str(job["scenario"]), repeats.who(job), news)
        except (OSError, ValueError) as problem:
            LOGGER.warning("The table of a repeating task was not updated: %s", type(problem).__name__)
        if job.get("repeat_id") and job.get("status") == "success":
            good = {key: job.get(key) for key in ("repeat_id", "profile", "launch_item", "artifacts", "scenario")}
            answer = repeats.answer_of(good, self.scenarios._get_scenario(good["scenario"]))  # before old recordings are removed
            self.uiCall.emit(lambda: self._keep_check(str(good["repeat_id"]), repeats.who(good), answer))
        for old in self.history.record(job) or []:
            repeats.discard(old)

    def _try_again(self, repeat_id):
        try:
            self.repeating.again(repeat_id, time.time(), OFFLINE)
        except OSError as problem:
            LOGGER.warning("A repeating task was not put off: %s", type(problem).__name__)
        self.changed.emit()

    def _keep_check(self, repeat_id, profile, answer):
        try:
            self.repeating.worked(repeat_id, profile, time.time(), answer)
        except OSError as problem:
            LOGGER.warning("The check of a repeating task was not kept: %s", type(problem).__name__)
        self.changed.emit()

    def _keep_failure(self, repeat_id, profile, error):
        try:
            if self.repeating.failed(repeat_id, profile, error):
                scenario = next((row["scenario"] for row in self.repeating.rows if row["id"] == repeat_id), "")
                self.repeatFailed.emit(scenario, profile, error)
        except OSError as problem:
            LOGGER.warning("The failure of a repeating task was not kept: %s", type(problem).__name__)
        self.changed.emit()

    def _keep_news(self, repeat_id, text):
        try:
            self.repeating.tell(repeat_id, text, time.time())
        except OSError as problem:
            LOGGER.warning("The news of a repeating task was not kept: %s", type(problem).__name__)
        self.changed.emit()

    def add_repeat(self, names, scenario_name, inputs, minutes, field="", addresses=()):
        try:
            if not self.scenarios._ensure_allowed("operator"):
                return False
            self._repeat_specs({"scenario": scenario_name, "profiles": names, "inputs": {**inputs, field: addresses[0]} if addresses else inputs, "address_field": field, "addresses": addresses, "id": ""})  # what is wrong is told now, not at night
            self.repeating.add(self._workspace(), scenario_name, names, inputs, int(minutes), field, addresses)
        except Exception as problem:
            self._notify(str(problem))
            return False
        self._notify("The task repeats while CamouFlow is open. Stop it on the Runs page")
        self._tick_repeats()
        return True

    def change_repeat(self, repeat_id, names, inputs, minutes, field="", addresses=()):
        row = next((row for row in self.repeating.rows if row["id"] == repeat_id and row["workspace"] == self._workspace()), None)
        try:
            if row is None:
                raise ValueError("Unknown repeating task")
            if not self.scenarios._ensure_allowed("operator"):
                return False
            self._repeat_specs({**row, "profiles": names, "inputs": {**inputs, field: addresses[0]} if addresses else inputs, "address_field": field, "addresses": addresses})
            self.repeating.change(repeat_id, names, inputs, int(minutes), field, addresses)
        except Exception as problem:
            self._notify(str(problem))
            return False
        for job in self.queue.snapshot():
            if job.get("repeat_id") == repeat_id and job["status"] == "queued":
                self.queue.cancel(job["id"], workspace=self._workspace())
        self._notify("Saved. The task runs now and goes on repeating")
        self._tick_repeats()
        self.changed.emit()
        return True

    def _repeat_specs(self, row):
        from app.services.python_script import script_bundle
        from app.services.task_inputs import validate_inputs
        scenario = self.scenarios._get_scenario(row["scenario"])
        if scenario is None:
            raise ValueError("Scenario not found")
        error = self.scenarios._validate_scenario(scenario)
        if error:
            raise ValueError(error)
        inputs = validate_inputs(scenario.steps, row["inputs"])
        library = {s.name: {"steps": s.steps, "description": s.description or ""} for s in self.scenarios._list_scenarios()}
        digest, _ = script_bundle(scenario.steps, library)
        if digest and not self._python_approved(digest):
            raise ValueError("This scenario has Python code. Run it once and approve it, then repeat")
        accounts = {account["name"]: account for account in self._accounts()}
        names = [name for name in row["profiles"] if name in accounts]
        if not names:
            raise ValueError("Select existing profiles")
        field = str(row.get("address_field") or "")
        each = [{field: address} for address in row.get("addresses") or []] if field else []
        if len(names) * len(each) > 200:
            raise ValueError("Up to 200 runs at a time: take fewer addresses or profiles")
        places = [({"launch_item": one[field], "launch_place": place}, validate_inputs(scenario.steps, {**inputs, **one})) for place, one in enumerate(each)] or [({}, inputs)]
        launch = {"launch_id": uuid.uuid4().hex, "launched": time.time()} if len(names) * len(places) > 1 else {}
        return [{"profile": name, "scenario": scenario.name, "workspace": self._workspace(), "profile_id": str(accounts[name].get("id") or ""),
                 "steps": copy.deepcopy(scenario.steps), "description": scenario.description or "", "policy": "unchanged", "pool": "",
                 "library": library, "debug": False, "inputs": dict(filled), "repeat_id": row["id"], **launch, **item} for item, filled in places for name in names]

    def _tick_repeats(self):
        workspace, now = self._workspace(), time.time()
        waiting = self.repeating.due(workspace, now)
        if not waiting:
            return
        jobs = self.queue.snapshot()
        repeated = {row["id"] for row in self.repeating.rows}
        if self.queue.paused and any(job["status"] == "queued" and job.get("repeat_id") not in repeated for job in jobs):
            return  # the person has paused their own work: do not start it for them
        for row in waiting:
            if any(job.get("repeat_id") == row["id"] and job["status"] in ("queued", "running") for job in jobs):
                self.repeating.done(row["id"], now, False, "Skipped once: the previous run had not finished")
                continue
            if self._connection.lost() and not internet.is_near(row["inputs"], getattr(self.scenarios._get_scenario(row["scenario"]), "steps", None)):
                self.repeating.wait(row["id"], OFFLINE)
                continue
            try:
                specs = self._repeat_specs(row)
                open_now = {*self.profiles._live_browsers, *self.profiles._pending_starts}
                free = [spec for spec in specs if spec["profile"] not in open_now]
                if free:
                    self.queue.forget_repeat(row["id"])
                    self.queue.enqueue(free, now)
                    if self.queue.paused:
                        self.queue.configure(self.queue.parallelism, False)
                self.repeating.done(row["id"], now, bool(free), "" if len(free) == len(specs) else "Skipped once where the profile was open")
            except Exception as problem:
                self.repeating.done(row["id"], now, False, str(problem))
        self.changed.emit()

    @staticmethod
    def _clock(moment):
        if not moment:
            return ""
        when = datetime.fromtimestamp(moment)
        return when.strftime("%H:%M" if when.date() == datetime.now().date() else "%Y-%m-%d %H:%M")

    @pyqtProperty("QVariantList", notify=changed)
    def repeats(self):
        workspace = self._workspace()
        return [{"id": row["id"], "scenario": row["scenario"], "profiles": len(row["profiles"]), "addresses": len(row.get("addresses") or []), "every": repeats.EVERY[row["minutes"]], "note": row["note"], "failedIn": row.get("failed_in") or "", "failedWhy": row.get("failed_why") or "", "news": row.get("news") or "",
                 "checked": self._clock(row.get("checked") or 0), "answer": row.get("answer") or "" if len(row["profiles"]) == 1 and len(row.get("addresses") or []) < 2 else "",
                 "newsTime": datetime.fromtimestamp(row.get("news_time") or 0).strftime("%Y-%m-%d %H:%M"),
                 "next": "" if row["note"] == OFFLINE else datetime.fromtimestamp(row["next"]).strftime("%H:%M" if row["next"] - time.time() < 43200 else "%Y-%m-%d %H:%M"),
                 "table": bool(repeats.tables(row["id"]))} for row in getattr(getattr(self, "repeating", None), "rows", []) if row["workspace"] == workspace]

    @pyqtSlot(result=bool)
    def asksBeforeClosing(self):  # noqa: N802
        """Never when Windows itself is shutting down: a window that refuses would hold it."""
        app = QGuiApplication.instance()
        return bool(self.repeats) and not (app is not None and app.isSavingSession())

    @pyqtSlot(str)
    def stopRepeat(self, repeat_id):  # noqa: N802
        self.repeating.remove(repeat_id)
        for job in self.queue.snapshot():
            if job.get("repeat_id") == repeat_id and job["status"] == "queued":
                self.queue.cancel(job["id"], workspace=self._workspace())
        self._notify("The task does not repeat any more. Its table is kept in the outputs folder")
        self.changed.emit()

    @pyqtSlot(str)
    def openRepeat(self, repeat_id):  # noqa: N802
        self._show_results(repeats.copies(repeat_id))
        self.repeating.seen(repeat_id)
        self.changed.emit()

    def _tick_repeating(self):
        """Apart from the queue: trouble here must not pause the work that a person has started."""
        try:
            self._tick_repeats()
        except Exception as problem:
            if not getattr(self, "_repeat_told", False):
                self._repeat_told = True
                self._notify(f"Repeating tasks stopped working: {type(problem).__name__}. Restart CamouFlow")
            LOGGER.warning("Repeating tasks", exc_info=True)

    def _tick_queue(self):
        try:
            self.queue.tick(workspace=self._workspace())
        except Exception as exc:
            self.queue.paused = True
            self._notify(f"Queue paused: execution state could not be saved ({type(exc).__name__}). Check storage before resuming.")
            self.refresh()

    def _check_selection_workspace(self):
        workspace = self._workspace()
        if workspace != self._selection_workspace:
            self._selection_workspace = workspace
            self.clearSelection()
            self._selected = ""
            self._details = ""
            self._pending_selector_repair = None
            self._selector_repair = None
            self.queue.configure(self.queue.parallelism, True)
            self.refresh()

    @pyqtSlot(object)
    def _invoke(self, callback):
        callback()

    @pyqtProperty(bool, notify=changed)
    def debugEnabled(self):
        return self._debug_enabled

    @pyqtSlot(bool)
    def setDebugEnabled(self, enabled):
        self._debug_enabled = enabled
        self.changed.emit()

    def _show_debugger(self, job, session):
        if session.stop_requested():
            return
        snapshots = {name: row["steps"] for name, row in job.get("library", {}).items()}
        snapshots[job["scenario"]] = job["steps"]
        window = ScenarioDebuggerWindow(session, snapshots=snapshots)
        self._debug_windows[job["id"]] = window
        window.destroyed.connect(lambda: self._debug_windows.pop(job["id"], None))
        window.show()
        window.raise_()

    def _script_event(self, job_id, event):
        window = self._debug_windows.get(job_id)
        if window:
            window.append_script_event(event)

    def _debug_update(self, job_id, update):
        window = self._debug_windows.get(job_id)
        if window:
            window.apply_update(update)

    def _debug_finished(self, job_id):
        window = self._debug_windows.get(job_id)
        if window:
            window.mark_finished()

    @pyqtProperty(QObject, constant=True)
    def jobsModel(self):
        return self._model

    @pyqtProperty(QObject, constant=True)
    def historyModel(self):
        return self._history_model

    @pyqtProperty(int, notify=changed)
    def parallelism(self):
        return self.queue.parallelism

    @pyqtProperty(bool, notify=changed)
    def paused(self):
        return self.queue.paused

    @pyqtProperty(bool, notify=changed)
    def busy(self):
        return self._busy

    @pyqtProperty(str, notify=changed)
    def preview(self):
        return self._preview

    @pyqtProperty(str, notify=changed)
    def details(self):
        return self._details

    @pyqtProperty(str, notify=changed)
    def selectedJob(self):
        return self._selected

    @pyqtProperty(bool, notify=changed)
    def selectorRepairAvailable(self):  # noqa: N802
        return bool(self._selector_repair and not get_server_session().enabled)

    @pyqtSlot(bool)
    def setEditorDraftsPresent(self, present):  # noqa: N802
        self._editor_drafts_present = present

    @pyqtProperty(str, notify=changed)
    def selectedProfiles(self):
        return "\n".join(self._selection)

    @pyqtProperty(str, notify=changed)
    def runQuery(self):
        return self._run_query

    @pyqtProperty(str, notify=changed)
    def runStatus(self):
        return self._run_status

    @pyqtSlot(str, str)
    def setRunFilters(self, query, status):
        status = status.strip().lower()
        if status and status not in TERMINAL | {"queued", "running"}:
            return
        if (query, status) == (self._run_query, self._run_status):
            return
        self._run_query, self._run_status = query, status
        self.refresh()

    def _matches_run(self, row):
        if self._run_status and row.get("status") != self._run_status:
            return False
        query = self._run_query.strip().casefold()
        return not query or any(query in str(row.get(key) or "").casefold() for key in ("scenario", "profile", "error", "launch_item"))

    @pyqtSlot(str)
    def prepareRun(self, names):
        self._selection = self._names(names)
        self.changed.emit()
        self.state.setPage("ScenarioRuns")

    @pyqtSlot(str, bool)
    def selectProfile(self, name, selected):
        if selected and name not in self._selection:
            self._selection.append(name)
        elif not selected and name in self._selection:
            self._selection.remove(name)
        self.changed.emit()

    @pyqtSlot("QVariantList", bool)
    def selectProfiles(self, names, selected):
        """Many at once: the pages are told only when the whole selection is ready."""
        names = list(dict.fromkeys(str(name) for name in names))
        chosen = set(names)
        kept = [name for name in self._selection if name not in chosen]
        self._selection = kept + names if selected else kept
        self.changed.emit()

    @pyqtSlot()
    def clearSelection(self):
        self._selection = []
        self.changed.emit()

    def _notify(self, message):
        self.message.emit(message)
        self.state.notify(message)

    @pyqtSlot()
    def refresh(self):
        rows = []
        workspace = self._workspace()
        for job in reversed(self.queue.snapshot()):
            if job.get("workspace") != workspace or not self._matches_run(job):
                continue
            rows.append({**job, "files": run_results.count(job), "due": datetime.fromtimestamp(job["due"]).strftime("%Y-%m-%d %H:%M"),
                         "duration": f"{max(0, (job.get('finished') or time.time()) - job['started']):.1f}s" if job["started"] else "—"})
        if rows != self._model.rows():
            self._model.set_rows(rows)
        shown = {row["id"] for row in rows}  # a finished job moves to history once it leaves the queue
        past = self.history.list(workspace)
        history_rows = [self._history_row(row) for row in past
                        if row.get("id") not in shown and self._matches_run(row)][:120]
        if history_rows != self._history_model.rows():
            self._history_model.set_rows(history_rows)
        self._launch = launch_results.newest([*past, *(job for job in self.queue.snapshot() if job.get("workspace") == workspace)])
        if self._selected:
            self._read_selected(self._selected)
        self.changed.emit()

    @pyqtProperty("QVariantMap", notify=changed)
    def lastLaunch(self):  # noqa: N802
        return {**launch_results.summary(getattr(self, "_launch", [])), "again": len(self._failed_of_launch())}

    @staticmethod
    def _time_label(value):
        return datetime.fromtimestamp(value).strftime("%Y-%m-%d %H:%M:%S") if value else "—"

    @classmethod
    def _history_row(cls, row):
        started = float(row.get("started") or 0)
        finished = float(row.get("finished") or 0)
        return {
            **row,
            "files": run_results.count(row),
            "started": cls._time_label(started),
            "finished": cls._time_label(finished),
            "duration": f"{max(0, finished - started):.1f}s" if started and finished else "—",
        }

    @staticmethod
    def _workspace():
        session = get_server_session()
        return f"{session.url}|{session.team_id}" if session.enabled else "local"

    @staticmethod
    def _names(text):
        return list(dict.fromkeys(n.strip() for n in text.splitlines() if n.strip()))

    def _accounts(self):
        if get_server_session().enabled and QThread.currentThread() == self.thread():
            return self.profiles._accounts_cache if self.profiles._accounts_session == get_server_session() else []
        return self.profiles._server_accounts() if get_server_session().enabled else db.db_get_accounts()

    @pyqtProperty(int, notify=changed)
    def waitingJobs(self):  # noqa: N802
        workspace = self._workspace()
        return sum(job["status"] == "queued" and job.get("workspace") == workspace for job in self.queue.snapshot())

    @pyqtSlot(str, str, str, str, str)
    def enqueue(self, names, scenario_name, when, policy, pool):
        self._enqueue(names, scenario_name, when, policy, pool)

    @pyqtSlot(str, str, str, str, str, result=bool)
    def addToQueue(self, names, scenario_name, when, policy, pool):  # noqa: N802
        return self._enqueue(names, scenario_name, when, policy, pool)

    @pyqtSlot(str, str, str, str, result=bool)
    def runNow(self, names, scenario_name, policy, pool):  # noqa: N802
        return OperationsBridge._run_at_once(self, names, scenario_name, policy, pool)

    def run_task(self, names, scenario_name, inputs):
        """The same task with the same inputs on every profile."""
        return self._run_at_once("\n".join(names), scenario_name, "unchanged", "", inputs)

    def _run_at_once(self, names, scenario_name, policy, pool, inputs=None, each=None):
        """Queue the jobs and let the queue run; Python scenarios start after their approval."""
        earlier = self._pending_python
        self._start_after_enqueue = True
        try:
            return self._enqueue(names, scenario_name, "", policy, pool, inputs, **({"each": each} if each else {}))
        finally:
            self._start_after_enqueue = False
            # Remember which approval request belongs to this run, not to an older one.
            if self._pending_python is not earlier:
                self._start_pending = self._pending_python

    def _queued(self, count):
        if getattr(self, "_start_after_enqueue", False):
            self.queue.configure(self.queue.parallelism, False)
            self._notify(f"Started {count} run(s). Keep the application open.")
        elif self.queue.paused:
            self._notify(f"Queued {count} job(s). The queue is paused: press Resume to start.")
        else:
            self._notify(f"Queued {count} job(s). Keep the application open.")

    @pyqtSlot(str, str, "QVariantMap", result=bool)
    def enqueueTask(self, profile, scenario_name, inputs):  # noqa: N802
        return self._enqueue(profile, scenario_name, "", "unchanged", "", inputs)

    @pyqtSlot("QVariantList", str, str, bool, bool, result=str)
    def visitSites(self, names, text, pace, light=False, hidden=False):  # noqa: N802
        """Queue a walk over the sites for every profile and let the queue run. Returns what is wrong, or nothing."""
        try:
            if not self.scenarios._ensure_allowed("operator"):
                return "Your role cannot run scenarios"
            sites = site_visits.addresses(text)
            if pace not in site_visits.PACES:
                raise ValueError("Choose how long to stay on a site")
            accounts = {a["name"]: a for a in self._accounts()}
            selected = list(dict.fromkeys(str(name) for name in names))
            if not selected or any(name not in accounts for name in selected):
                raise ValueError("Select existing profiles")
            specs = [{"profile": name, "scenario": site_visits.NAME, "workspace": self._workspace(), "profile_id": str(accounts[name].get("id") or ""),
                      "steps": site_visits.steps(sites, pace, light), "hidden": bool(hidden), "description": "", "policy": "unchanged", "pool": "", "library": {}, "debug": False} for name in selected]
            self.queue.enqueue(specs, time.time())
            self.queue.configure(self.queue.parallelism, False)
        except Exception as problem:
            return str(problem)
        self._notify(f"Started {len(specs)} run(s). Keep the application open.")
        return ""

    @pyqtSlot(str, str, result=int)
    def visitMinutes(self, text, pace):  # noqa: N802
        try:
            return site_visits.minutes(len(site_visits.addresses(text)), pace)
        except (KeyError, ValueError):
            return 0

    def enqueue_batch(self, profile, scenario_name, rows):
        return self._enqueue(profile, scenario_name, "", "unchanged", "", batch_rows=rows)

    def run_addresses(self, names, scenario_name, inputs, field, addresses):
        """The same task for every address of a list, with one table of all the answers."""
        return self._run_at_once("\n".join(names), scenario_name, "unchanged", "", {**inputs, field: addresses[0]}, [{field: address} for address in addresses])

    def _enqueue(self, names, scenario_name, when, policy, pool, inputs=None, batch_rows=None, each=None):
        try:
            if not self.scenarios._ensure_allowed("operator"):
                return False
            scenario = self.scenarios._get_scenario(scenario_name.strip())
            if scenario is None:
                raise ValueError("Scenario not found")
            error = self.scenarios._validate_scenario(scenario)
            if error:
                raise ValueError(error)
            if inputs is not None:
                from app.services.task_inputs import validate_inputs
                inputs = validate_inputs(scenario.steps, inputs)
            if batch_rows is not None:
                from app.services.task_inputs import validate_inputs
                if not isinstance(batch_rows, list) or not 1 <= len(batch_rows) <= 200:
                    raise ValueError("Select 1-200 CSV rows")
                batch_rows = [{"row": row["row"], "inputs": validate_inputs(scenario.steps, row["inputs"])} for row in batch_rows]
                if any(type(row["row"]) is not int or not 1 <= row["row"] <= 200 for row in batch_rows):
                    raise ValueError("Invalid CSV row number")
            selected = self._names(names)
            accounts = {a["name"]: a for a in self._accounts()}
            if not selected or any(n not in accounts for n in selected):
                raise ValueError("Select existing profiles")
            if batch_rows is not None and len(selected) != 1:
                raise ValueError("Choose one profile for a CSV batch")
            due = datetime.strptime(when.strip(), "%Y-%m-%d %H:%M").timestamp() if when.strip() else time.time()
            if when.strip() and due < time.time() - 60:
                raise ValueError("Scheduled time is in the past")
            if policy not in {"unchanged", "check", "replace_failed"}:
                raise ValueError("Invalid proxy policy")
            if policy == "replace_failed" and not pool.strip():
                raise ValueError("Select a proxy pool for replacement")
            library = {s.name: {"steps": s.steps, "description": s.description or ""} for s in self.scenarios._list_scenarios()}
            from app.services.python_script import script_bundle
            digest, preview = script_bundle(scenario.steps, library)
            specs = [{"profile": n, "scenario": scenario.name, "workspace": self._workspace(),
                      "profile_id": str(accounts[n].get("id") or ""),
                      "steps": copy.deepcopy(scenario.steps), "description": scenario.description or "",
                      "policy": policy, "pool": pool.strip(), "library": library, "debug": self._debug_enabled}
                     for n in selected]
            if inputs is not None:
                for spec in specs:
                    spec["inputs"] = dict(inputs)
            if each:
                if len(each) * len(specs) > 200:
                    raise ValueError("Up to 200 runs at a time: take fewer addresses or profiles")
                specs = [{**copy.deepcopy(spec), "inputs": validate_inputs(scenario.steps, {**inputs, **one}), "launch_item": next(iter(one.values())), "launch_place": place} for place, one in enumerate(each) for spec in specs]
            if len(specs) > 1:
                launch = {"launch_id": uuid.uuid4().hex, "launched": time.time()}
                specs = [{**spec, **launch} for spec in specs]
            if batch_rows is not None:
                batch_id = uuid.uuid4().hex
                specs = [{**copy.deepcopy(specs[0]), "inputs": row["inputs"], "batch_id": batch_id,
                          "batch_row": row["row"], "batch_size": len(batch_rows)} for row in batch_rows]
            if digest and not self._python_approved(digest):
                self._pending_python = (copy.deepcopy(specs), due, digest, get_server_session(), self._workspace())
                self.pythonApprovalRequested.emit(preview)
                return True
            self.queue.enqueue(specs, due)
            self._queued(len(specs))
            return True
        except Exception as exc:
            self._notify(str(exc))
            return False

    def _python_approved(self, digest):
        approved = json.loads(db.db_get_setting("python_script_approvals") or "{}")
        return digest in approved.get(self._workspace(), [])

    @pyqtSlot(bool)
    def approvePython(self, approved):
        pending, self._pending_python = self._pending_python, None
        if not pending or not approved:
            return
        specs, due, digest, session, workspace = pending
        try:
            if session != get_server_session() or workspace != self._workspace():
                raise ValueError("Workspace changed. Configure this run again.")
            if not self.scenarios._ensure_allowed("operator"):
                return
            with db._STORAGE_LOCK:
                approvals = json.loads(db.db_get_setting("python_script_approvals") or "{}")
                approvals[workspace] = list(dict.fromkeys([*approvals.get(workspace, []), digest]))[-500:]
                db.db_set_setting("python_script_approvals", json.dumps(approvals))
            self.queue.enqueue(specs, due)
            self._start_after_enqueue = pending is getattr(self, "_start_pending", None)
            try:
                self._queued(len(specs))
            finally:
                self._start_after_enqueue = False
        except Exception as exc:
            self._notify(str(exc))

    @pyqtSlot(int, bool)
    def configure(self, parallelism, paused):
        try:
            self.queue.configure(parallelism, paused)
        except Exception as exc:
            self._notify(str(exc))

    @pyqtSlot(str)
    def cancel(self, job_id):
        try:
            self.queue.cancel(job_id, workspace=self._workspace())
        except Exception as exc:
            self._notify(f"Could not save queue cancellation ({type(exc).__name__}). Check storage and review running jobs.")

    @pyqtSlot()
    def clearFinished(self):
        try:
            self.queue.clear_finished(workspace=self._workspace())
        except Exception as exc:
            self._notify(f"Could not clear finished jobs ({type(exc).__name__}). Check storage before trying again.")
            return
        self._selected = ""
        self._details = ""
        self._selector_repair = None
        self._pending_selector_repair = None
        self.changed.emit()

    @pyqtSlot()
    def clearHistory(self):
        try:
            self.history.clear(self._workspace())
        except Exception as exc:
            self._notify(f"Could not clear run history ({type(exc).__name__}). Check storage before trying again.")
            return
        self._selected = ""
        self._details = ""
        self._selector_repair = None
        self._pending_selector_repair = None
        self.refresh()

    def isReserved(self, name):
        """Asked for every row of the list, so it must not touch the disk; `_reserve` checks real folders."""
        with self._reservation_lock:
            if not self._reserved:
                return False
            if name in self._reserved:
                return True
            names, folders = getattr(self, "_reserved_folders", (None, None))
            if names != self._reserved:
                folders = {_folder(n) for n in self._reserved}
                self._reserved_folders = (set(self._reserved), folders)
            return _folder(name) in folders

    def reservationLabel(self, name):
        with self._reservation_lock:
            return self._reservation_labels.get(name, "In use locally")

    def _reserve(self, names, reason="In use locally"):
        with self._reservation_lock:
            targets = {db.profile_dir_for_email(n).resolve() for n in names}
            occupied = {db.profile_dir_for_email(n).resolve() for n in self._reserved | set(self.profiles._live_browsers)}
            if targets & occupied:
                raise ValueError("Stop running profiles before this operation")
            if self.scenarios._run_cancel_event is not None:
                raise ValueError("Wait for the current scenario run to finish")
            self._reserved.update(names)
            self._reservation_labels.update({name: reason for name in names})
        self.uiCall.emit(self.profiles._render_accounts)

    def _release(self, names):
        with self._reservation_lock:
            self._reserved.difference_update(names)
            for name in names:
                self._reservation_labels.pop(name, None)
        self.uiCall.emit(self.profiles.refresh)

    def _run_job(self, job, cancel):
        if job["workspace"] != self._workspace():
            raise ValueError("Workspace changed. Switch back and explicitly retry this job.")
        from app.services.python_script import script_bundle
        from app.services.scenario_worker import run_worker, WorkerCleanupError
        digest, _ = script_bundle(job["steps"], job.get("library", {}))
        if digest and not self._python_approved(digest):
            raise ValueError("This Python scenario version requires local approval. Configure the run again.")
        cleanup_failed = False
        name = job["profile"]
        self._reserve([name], reason="Scenario running")
        client = ServerClient() if get_server_session().enabled else None
        locked = False
        shared = None
        heartbeat_stop = threading.Event()
        heartbeat_errors = []
        run_id = ""
        started = time.monotonic()
        try:
            if client:
                context = client.request("GET", "/api/v1/auth/context")
                memberships = context.get("teams", [])
                member = next((t for t in memberships if str(t.get("id")) == client.session.team_id), {})
                if not context.get("user", {}).get("is_superadmin") and not role_allows(member.get("role", ""), "operator"):
                    raise ValueError("Cloud operator permission required")
                rows = client.profiles()
                row = next((r for r in rows if str(r.get("id")) == job["profile_id"]), None)
                if row is None or row["name"] != name:
                    raise ValueError("Queued cloud profile was removed or renamed")
                proxies = client.proxies()
                proxy = next((p for p in proxies if p["id"] == row.get("proxy_id")), {})
                account = CloudWorkspaceSync._profile_from_remote(row, proxy.get("value", ""))
                if row.get("proxy_id") and not account_proxy(account):
                    raise ValueError("The proxy of this profile is not recognized, so the browser was not opened. Check it on the Proxies page")
                account["id"] = row["id"]
                account["_storage_scope"] = db.cloud_profile_scope(client.session.url, client.session.team_id, row["id"])
                client.lock_profile(row["id"])
                locked = True
                def renew():
                    while not heartbeat_stop.wait(40):
                        try:
                            client.heartbeat_profile_lock(row["id"])
                        except Exception as exc:
                            heartbeat_errors.append(str(exc))
                            cancel.set()
                            return
                threading.Thread(target=renew, daemon=True, name="queue-lock-heartbeat").start()
                from app.services import team_sessions
                shared = team_sessions.begin(client, account, row["id"], lambda text: self.uiCall.emit(lambda: self._notify(text)))
            else:
                account = next((a for a in db.db_get_accounts() if a["name"] == name), None)
                if account is None:
                    raise ValueError("Queued local profile was removed")
            with self._proxy_lock:
                if client:
                    candidates = [{**p, "assigned_to": p.get("assigned_profile_id")} for p in client.proxies() if p.get("group_name") == job["pool"]]
                    used = {r.get("proxy_id") for r in client.profiles() if r["id"] != account["id"]}
                    candidates = [p for p in candidates if p["id"] not in used]
                else:
                    pools = json.loads(db.db_get_setting("proxy_pools") or "{}")
                    candidates = pools.get(job["pool"], {}).get("proxies", [])
                    assignments = {account_proxy(a): a["name"] for a in db.db_get_accounts() if account_proxy(a) and a["name"] != name}
                    candidates = [p for p in candidates if p.get("value") not in assignments]
                value = choose_proxy(account, job["policy"], candidates, cancel)
                if cancel.is_set():
                    return {"status": "canceled", "error": "Canceled before proxy assignment"}
                if value != account_proxy(account):
                    if client:
                        if not role_allows(member.get("role", ""), "manager") and not context.get("user", {}).get("is_superadmin"):
                            raise ValueError("Replacing cloud proxies requires manager permission")
                        chosen = next(p for p in candidates if p["value"] == value)
                        client.update_profile(account["id"], {"proxy_id": chosen["id"]})
                        client.update_proxy(chosen["id"], {"assigned_profile_id": account["id"]})
                    else:
                        with db._STORAGE_LOCK:
                            fresh = json.loads(db.db_get_setting("proxy_pools") or "{}")
                            entries = fresh.get(job["pool"], {}).get("proxies", [])
                            chosen = next((p for p in entries if p.get("value") == value and p.get("assigned_to") in {None, "", name}), None)
                            occupied = any(account_proxy(a) == value and a["name"] != name for a in db.db_get_accounts())
                            if chosen is None or occupied:
                                raise ValueError("Proxy assignment changed during health check. Launch stopped.")
                            chosen["assigned_to"] = name
                            db.db_set_setting("proxy_pools", json.dumps(fresh, ensure_ascii=False))
                            db.db_update_account(name, CloudWorkspaceSync._proxy_fields(value))
                    account.update(CloudWorkspaceSync._proxy_fields(value))
            if cancel.is_set():
                return {"status": "canceled", "error": "Canceled before browser launch"}
            scenario = db.Scenario(job["scenario"], job["steps"], job["description"])
            if client:
                record = client.create_scenario_run({"profile_id": account["id"], "profile_name": name, "scenario_name": scenario.name, "logs": {"source": "desktop-queue", "queue_id": job["id"]}})
                run_id = str(record["id"])
            debug_session = None
            if job.get("debug"):
                debug_session = ScenarioDebugSession(
                    ui_invoke=self.uiCall.emit, cancel_event=cancel,
                    on_update=lambda update: self._debug_update(job["id"], update))
                debug_session.pause()
                self.uiCall.emit(lambda: self._show_debugger(job, debug_session))
            async def execute():
                engine = account.get("_browser_engine") or account.get("browser_engine") or "camoufox"
                account["_browser_engine"] = engine
                account["_browser_settings"] = account.get(db.browser_settings_key(engine), {})
                if job.get("hidden"):
                    account["_browser_settings"] = {**(account["_browser_settings"] or {}), "headless": True}
                runner = ScenarioExecutor(account, account_proxy(account), scenario, keep_browser_open=False, cancel_event=cancel, debug_session=debug_session)
                from app.services.task_inputs import configure_task_run, one_window
                clean = dict(runner.variables)
                configure_task_run(runner, job, db.OUTPUTS_DIR)
                keep = client is None and one_window(job)
                if debug_session:
                    runner.add_process_exit_callback(debug_session.notify_browser_closed)
                runner._scenario_library = {name: db.Scenario(name, row["steps"], row.get("description")) for name, row in job.get("library", {}).items()}
                if client:
                    runner._tag_updater = lambda tag: client.update_profile(account["id"], {"group_name": tag})
                try:
                    await runner.start()
                    current = job
                    while True:
                        runner.hold_window = keep and self.queue.has_follower(current["id"])
                        await runner.start_run_capture()
                        ok, reason = await runner._execute_steps(scenario.steps, scenario.name, scenario_path=None)
                        result = {"status": "success" if ok else "failed", "error": reason or "", "artifacts": str(runner._run_artifact_dir or "")}
                        # After a failure the next page gets a new browser, as every run did before.
                        if not keep or not ok or cancel.is_set() or not self.queue.has_follower(current["id"]):
                            return result
                        await runner.stop_run_capture()
                        try:
                            await runner.fresh_tab(clean)
                            # A shop that gets page after page without a breath takes it for an attack.
                            until = time.monotonic() + random.uniform(1, 3)
                            while time.monotonic() < until and not cancel.is_set():
                                await asyncio.sleep(0.1)
                        except Exception:
                            LOGGER.warning("The window cannot go on with the list; the next page opens a new one")
                            return result
                        following = self.queue.hand_over(current["id"], result)
                        if following is None:
                            return result
                        current = following
                        configure_task_run(runner, current, db.OUTPUTS_DIR)
                except Exception as exc:
                    return {"status": "failed", "error": str(exc), "artifacts": str(runner._run_artifact_dir or "")}
                finally:
                    try:
                        await runner.stop_run_capture()
                    finally:
                        await runner.close(force=True)
            try:
                if digest:
                    updater = (lambda tag: client.update_profile(account["id"], {"group_name": tag})) if client else None
                    def script_event(event):
                        self.uiCall.emit(lambda: self._script_event(job["id"], event))
                    result = run_worker(account, job, cancel, debug_session, updater, script_event if debug_session else None)
                else:
                    result = asyncio.run(execute())
            finally:
                if debug_session:
                    debug_session.request_stop()
                    self.uiCall.emit(lambda: self._debug_finished(job["id"]))
            if heartbeat_errors:
                result.update(status="failed", error="Cloud profile lock lost: " + heartbeat_errors[0])
            if client and run_id:
                client.update_scenario_run(run_id, {"status": "canceled" if cancel.is_set() else result["status"], "error": result["error"], "duration_ms": int((time.monotonic() - started) * 1000)})
            return result
        except WorkerCleanupError:
            cleanup_failed = True
            with self._reservation_lock:
                self._reservation_labels[name] = "Cleanup required"
            self.uiCall.emit(self.profiles._render_accounts)
            raise
        except Exception as exc:
            if client and run_id:
                try:
                    client.update_scenario_run(run_id, {"status": "failed", "error": str(exc), "duration_ms": int((time.monotonic() - started) * 1000)})
                except Exception:
                    pass
            raise
        finally:
            heartbeat_stop.set()
            if client and locked and not cleanup_failed:
                if shared is not None:
                    shared.finish()
                try:
                    client.unlock_profile(job["profile_id"])
                except Exception as exc:
                    self.uiCall.emit(lambda error=str(exc): self._notify("Could not release cloud lock: " + error))
            if not cleanup_failed:
                self._release([name])

    @pyqtSlot(str)
    def selectJob(self, job_id):
        self._read_selected(job_id)
        self.changed.emit()

    def _read_selected(self, job_id):
        job = self._find_run(job_id)
        self._selector_repair = self._read_selector_repair(job)
        self._selected = job_id if job else ""
        self._details = self._describe_run(job) if job else ""
        if job and job.get("artifacts"):
            for name, label in (("python.jsonl", "Python output"), ("error.json", "Failure details"), ("selector-repair.json", "Selector repair")):
                preview = self._artifact_preview(Path(job["artifacts"]) / name)
                if preview:
                    self._details += f"\n\n{label}:\n{preview}"

    @classmethod
    def _describe_run(cls, job):
        """The facts a person needs first; the complete record stays in the run's files."""
        started, finished = float(job.get("started") or 0), float(job.get("finished") or 0)
        lines = [("Scenario", job.get("scenario")), ("Profile", job.get("profile")), ("Result", str(job.get("status") or "").capitalize()),
                 ("Error", job.get("error")), ("Started", cls._time_label(started) if started else ""),
                 ("Finished", cls._time_label(finished) if finished else ""),
                 ("Duration", f"{max(0, finished - started):.1f} s" if started and finished else ""),
                 ("CSV row", f"{job['batch_row']} of {job.get('batch_size')}" if job.get("batch_row") else ""),
                 ("Files", job.get("artifacts"))]
        return "\n".join(f"{label + ':':<11}{value}" for label, value in lines if value)

    def _read_selector_repair(self, job):
        if not job or job.get("status") != "failed":
            return None
        directory = self._artifact_directory(job)
        if directory is None:
            return None
        try:
            path = (directory / "selector-repair.json").resolve()
            if path.parent != directory or not path.is_file() or path.stat().st_size > 32768:
                return None
            proposal = json.loads(path.read_text(encoding="utf-8-sig"))
            if proposal.get("status") != "awaiting_confirmation" or proposal.get("scenario") != job.get("scenario") or proposal.get("verified") is not True:
                return None
            index = proposal.get("step_index")
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                return None
            if not all(isinstance(proposal.get(key), str) for key in ("original_selector", "replacement_selector", "verified_page", "definition_hash")):
                return None
            return proposal
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return None

    @pyqtSlot(str)
    def requestSelectorRepair(self, job_id):  # noqa: N802
        self._pending_selector_repair = None
        if get_server_session().enabled or not self.scenarios._ensure_allowed("manager"):
            self._notify("Selector repair saving is available for local scenarios only")
            return
        if self._editor_drafts_present:
            self._notify("Save or discard unsaved editor fields before reviewing a repair")
            return
        job = self._find_run(job_id)
        proposal = self._read_selector_repair(job)
        if proposal is None:
            self._notify("No verified selector proposal is available for this failed run")
            return
        from app.services.scenario_definition import definition_hash
        current = db.db_get_scenario(proposal["scenario"])
        if current is None or definition_hash(current.steps) != proposal["definition_hash"] or proposal["step_index"] >= len(current.steps):
            self._notify("The saved scenario changed; run it again to generate a current proposal")
            return
        frame_scope = current.steps[proposal["step_index"]].get("frame_selector")
        self._pending_selector_repair = (copy.deepcopy(proposal), job_id, self._workspace())
        self.selectorRepairApprovalRequested.emit(
            f"Scenario: {proposal['scenario']}\nStep: {int(proposal['step_index']) + 1}\n\n"
            f"Frame: {json.dumps(frame_scope, ensure_ascii=False) if frame_scope else 'Main document'}\n\n"
            f"Old selector:\n{proposal['original_selector']}\n\n"
            f"New CSS selector:\n{proposal['replacement_selector']}\n\n"
            f"Verified page: {proposal['verified_page']}\n\n"
            "Save this selector for future launches? No action will run now. "
            "Previously queued jobs keep their frozen definitions."
        )

    @pyqtSlot(bool)
    def approveSelectorRepair(self, approved):  # noqa: N802
        pending, self._pending_selector_repair = self._pending_selector_repair, None
        if not pending or approved is not True:
            return
        from app.services.scenario_definition import definition_hash
        from app.services.selector_repair import apply_selector_repair

        proposal, job_id, workspace = pending
        try:
            if get_server_session().enabled or self._workspace() != workspace or not self._find_run(job_id):
                raise ValueError("Workspace changed; review the proposal again")
            if not self.scenarios._ensure_allowed("manager"):
                return
            if self._editor_drafts_present:
                raise ValueError("Save or discard unsaved editor fields before applying a repair")
            name = proposal["scenario"]
            if self.scenarios._run_cancel_event is not None or any(job.get("status") == "running" and job.get("scenario") == name for job in self.queue.snapshot()):
                raise ValueError("Wait for this scenario's active runs to finish before changing its selector")
            with db._STORAGE_LOCK:
                current = db.db_get_scenario(name)
                if current is None:
                    raise ValueError("The saved scenario is no longer available")
                if self.scenarios.selectedName == name and definition_hash(self.scenarios._current_steps) != definition_hash(current.steps):
                    raise ValueError("Save or discard unsaved editor changes before applying a repair")
                patched = apply_selector_repair(current.steps, proposal, confirmed=True)
                db.db_save_scenario(name, patched, current.description)
            if self.scenarios.selectedName == name:
                self.scenarios._set_selected(db.Scenario(name, patched, current.description))
            self.scenarios.scenarioSaved.emit()
            self.scenarios.refresh()
            job = self._find_run(job_id)
            directory = self._artifact_directory(job)
            if directory:
                path = (directory / "selector-repair.json").resolve()
                if path.parent == directory:
                    try:
                        db._atomic_write_text(path, json.dumps({**proposal, "status": "saved", "applied": True, "saved_at": time.time()}, ensure_ascii=False, indent=2))
                    except OSError:
                        self._notify("Selector saved, but its artifact receipt could not be updated")
            self._selector_repair = None
            self.changed.emit()
            self._notify("Selector saved. Start a new run when ready; queued snapshots and failed actions were not repeated.")
        except Exception as exc:
            self._notify(str(exc))

    @staticmethod
    def _artifact_preview(path):
        try:
            path = path.resolve()
            if not path.is_relative_to(db.OUTPUTS_DIR.resolve()) or not path.is_file():
                return ""
            with path.open("rb") as source:
                size = source.seek(0, 2)
                source.seek(max(0, size - 32768))
                text = source.read(32768).decode("utf-8", errors="replace")
            return ("[Showing the last 32 KiB; open artifacts for the complete file.]\n" if size > 32768 else "") + text
        except (OSError, RuntimeError, ValueError) as exc:
            return f"Artifact preview unavailable ({type(exc).__name__})."

    @pyqtSlot(str, str)
    def openResultFile(self, job_id, kind):
        job = self._find_run(job_id) or {}
        directory = self._artifact_directory(job)
        if directory is None:
            self._notify("No artifacts available")
            return
        choices = {"screenshot": ("page.png", "viewport.png"), "trace": ("trace.zip",)}
        path = next(((directory / n).resolve() for n in choices.get(kind, ())
                     if (directory / n).is_file() and (directory / n).resolve().is_relative_to(db.OUTPUTS_DIR.resolve())), None)
        if path is None:
            self._notify("Requested artifact was not captured")
        elif kind == "screenshot":
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self._notify("Could not open screenshot")
        else:
            import subprocess
            import sys
            command = [sys.executable, "--show-trace", str(path)] if getattr(sys, "frozen", False) else [sys.executable, "-m", "playwright", "show-trace", str(path)]
            def viewer():
                log = directory / "trace-viewer.log"
                try:
                    if not log.resolve().is_relative_to(db.OUTPUTS_DIR.resolve()):
                        raise OSError("Invalid trace viewer log path")
                    with log.open("w", encoding="utf-8") as output:
                        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        code = process.wait()
                    if code:
                        self.uiCall.emit(lambda: self._notify(f"Trace viewer exited with an error. Check {log}; the Playwright viewer requires its Chromium browser installation."))
                except OSError as exc:
                    self.uiCall.emit(lambda error=str(exc): self._notify("Cannot launch trace viewer: " + error))
            threading.Thread(target=viewer, daemon=True, name="trace-viewer").start()

    def _failed_of_launch(self):
        """Runs of the last launch that did not work and are still in the queue: the history does not keep their steps."""
        ids = {job["id"] for job in getattr(self, "_launch", []) if job.get("status") in TERMINAL and job["status"] != "success"}
        return [job for job in self.queue.snapshot() if job["id"] in ids] if ids else []

    @pyqtSlot(result=bool)
    def retryFailed(self):  # noqa: N802
        """Once more, but only what did not work; the answers join the table of the same launch."""
        failed = self._failed_of_launch()
        if not failed or not self.scenarios._ensure_allowed("operator"):
            return False
        try:
            self.queue.enqueue([_job_again(job) for job in failed], time.time())
            self.queue.configure(self.queue.parallelism, False)
        except Exception as problem:
            self._notify(str(problem))
            return False
        self._notify(f"Started {len(failed)} run(s). Keep the application open.")
        return True

    @pyqtSlot(str)
    def retry(self, job_id):
        job = next((j for j in self.queue.snapshot() if j["id"] == job_id), None)
        if not job or job["status"] not in TERMINAL:
            self._notify("Select a finished job")
            return
        if job["workspace"] != self._workspace() or not self.scenarios._ensure_allowed("operator"):
            self._notify("Switch to the original workspace before retrying")
            return
        try:
            self.queue.enqueue([_job_again(job)], time.time())
        except Exception as exc:
            self._notify(str(exc))

    @pyqtSlot(str)
    def openArtifacts(self, job_id):
        job = self._find_run(job_id) or {}
        path = self._artifact_directory(job)
        if path is None:
            self._notify("No artifacts available")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self._notify("Could not open artifact directory")

    @pyqtSlot()
    def openLaunch(self):  # noqa: N802
        """One table with the answers of every profile of the last launch."""
        try:
            found = launch_results.collect(getattr(self, "_launch", []))
        except PermissionError:
            self._notify("Close the table in Excel first: it cannot be renewed while it is open")
            return
        except (OSError, ValueError) as problem:
            self._notify(f"The common result was not made: {type(problem).__name__}")
            return
        self._show_results(found)

    @pyqtSlot(str)
    def openResults(self, job_id):
        self._show_results(run_results.files(str((self._find_run(job_id) or {}).get("artifacts") or "")))

    def _show_results(self, found):
        if not found:
            self._notify("The result files are no longer there")
            return
        table = table_view.read(found[0]) if len(found) == 1 else None
        if table is not None:
            self.tableReady.emit(table)
            return
        self._open_outside(found)

    @pyqtSlot(str, bool)
    def openTableFile(self, path, folder):  # noqa: N802
        """From the window with the table: its file or the folder where it lies, never anything outside of the results."""
        place = Path(path).resolve()
        if not place.is_relative_to(db.OUTPUTS_DIR.resolve()) or not place.is_file():
            self._notify("The result files are no longer there")
        elif folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(place.parent)))
        else:
            table = table_view.read(place, limit=200_000) if self.opensWorkbooks else None
            if table is not None:
                try:
                    place = workbook.beside(table_view.in_words(table, getattr(self, "language", None)), db.OUTPUTS_DIR / "opened")
                except OSError as problem:  # then the file itself, as before
                    LOGGER.warning("The workbook was not made: %s", type(problem).__name__)
            self._open_outside([place])

    @pyqtProperty(bool, constant=True)
    def opensWorkbooks(self):  # noqa: N802
        return run_results.has_program(Path("table.xlsx"))

    @pyqtSlot(str)
    def copyTable(self, path):  # noqa: N802
        place = Path(path).resolve()
        text = table_view.as_text(place, getattr(self, "language", None)) if place.is_relative_to(db.OUTPUTS_DIR.resolve()) else ""
        if text:
            QGuiApplication.clipboard().setText(text)
            self._notify("The table is copied. Paste it into Excel or Google Sheets")

    def _open_outside(self, found):
        try:
            opened = run_results.show(found)
        except OSError:
            opened = False
        if not opened:
            self._notify("The result could not be opened. Press Details, then Files")

    @staticmethod
    def _artifact_directory(job):
        try:
            if job.get("artifacts"):
                path = Path(job["artifacts"]).resolve()
                if path.is_dir() and path.is_relative_to(db.OUTPUTS_DIR.resolve()):
                    return path
        except (OSError, RuntimeError, ValueError):
            pass
        return None

    def _find_run(self, run_id):
        job = next((j for j in self.queue.snapshot() if j["id"] == run_id), None) or self.history.get(run_id)
        return job if job and job.get("workspace") == self._workspace() else None

    def _background(self, names, work):
        if self._busy:
            self._notify("Wait for the current workspace operation")
            return
        try:
            self._reserve(names)
        except Exception as exc:
            self._notify(str(exc))
            return
        self._busy = True
        self.changed.emit()
        def worker():
            try:
                result = work()
            except Exception as exc:
                result = str(exc)
            finally:
                self._release(names)
            def done():
                self._busy = False
                self._notify(str(result))
                self.state.refreshAll()
                self.changed.emit()
            self.uiCall.emit(done)
        threading.Thread(target=worker, daemon=True, name="workspace-operation").start()

    @pyqtSlot(str, str, str)
    def previewBulk(self, names, action, value):
        self._plan = None
        try:
            if get_server_session().enabled:
                raise ValueError("Bulk local edits require local mode; cloud profiles are not modified")
            selected = self._names(names)
            accounts = {a["name"]: a for a in db.db_get_accounts()}
            if not selected or any(n not in accounts for n in selected):
                raise ValueError("Select existing local profiles")
            if action == "tag":
                updates = {"stage": value.strip()}
            elif action == "proxy":
                updates = CloudWorkspaceSync._proxy_fields(value.strip())
                if not updates:
                    raise ValueError("Enter a valid proxy URL, including scheme and port")
            elif action == "settings":
                payload = json.loads(value)
                if set(payload) != {"engine", "settings"} or payload["engine"] not in {"camoufox", "cloakbrowser"} or not isinstance(payload["settings"], dict):
                    raise ValueError('Expected {"engine":"camoufox","settings":{...}}')
                updates = {"_browser_engine": payload["engine"], payload["engine"] + "_settings": payload["settings"]}
            else:
                raise ValueError("Unknown bulk action")
            self._plan = {"names": selected, "before": {n: accounts[n] for n in selected}, "updates": updates}
            self._preview = json.dumps({"profiles": selected, "changes": updates}, ensure_ascii=False, indent=2)
        except Exception as exc:
            self._preview = str(exc)
        self.changed.emit()

    @pyqtSlot()
    def applyBulk(self):
        plan = copy.deepcopy(self._plan)
        if not plan or get_server_session().enabled:
            self._notify("Create a local changes preview first")
            return
        def apply():
            with db._STORAGE_LOCK:
                accounts = db._load_accounts_raw()
                current = {a["name"]: a for a in db.db_get_accounts()}
                if any(current.get(n) != plan["before"][n] for n in plan["names"]):
                    raise ValueError("Profiles changed after preview. Review a new preview.")
                changed = [db._normalize_account({**a, **plan["updates"]}) if a["name"] in plan["names"] else a for a in accounts]
                db._save_accounts_raw(changed)
            return f"Updated {len(plan['names'])} profile(s)"
        self._plan = None
        self._background(plan["names"], apply)

    @pyqtSlot(str, str, bool, bool)
    def exportBackup(self, name, destination, sessions, secrets):
        if get_server_session().enabled:
            self._notify("Switch to local mode to export local browser files")
            return
        path = QUrl(destination).toLocalFile() if destination.startswith("file:") else destination
        self._background([name], lambda: (export_profile(name, Path(path), sessions, secrets), "Archive saved and checksummed")[1])

    @pyqtSlot(str, str)
    def exportSelected(self, names, destination):
        if get_server_session().enabled:
            self._notify("Switch to local mode to export local profiles")
            return
        selected = self._names(names)
        if not selected:
            self._notify("Select profiles first")
            return
        folder = Path(QUrl(destination).toLocalFile())
        def work():
            import uuid
            if not folder.is_dir():
                raise ValueError("Select an existing output directory")
            completed = []
            for name in selected:
                path = folder / f"{db._safe_profile_name(name)[:80]}-{uuid.uuid4().hex[:8]}.zip"
                try:
                    export_profile(name, path, False, False)
                except Exception as exc:
                    return f"Exported {len(completed)}/{len(selected)} profiles; stopped at {name}: {exc}. Existing exports were retained."
                completed.append(path)
            return f"Exported {len(completed)} metadata archives without secrets or sessions"
        self._background(selected, work)

    @pyqtSlot(str, str, bool)
    def restoreBackup(self, source, new_name, import_scenarios):
        if get_server_session().enabled:
            self._notify("Switch to local mode to restore a local profile")
            return
        path = QUrl(source).toLocalFile() if source.startswith("file:") else source
        self._background([new_name], lambda: f"Restored to {restore_profile(Path(path), new_name, import_scenarios)}")

    def shutdown(self):
        self.timer.stop()
        for window in list(self._debug_windows.values()):
            window.close()
        self.queue.shutdown()
