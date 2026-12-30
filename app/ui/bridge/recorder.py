"""QML recording controls, using the existing profile reservation and editor."""

from __future__ import annotations

import asyncio
import copy
import json
import re
import threading
from urllib.parse import urlsplit

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

from app.core.browser_interface import BrowserInterface
from app.services.proxy_policy import account_proxy
from app.services.question_recorder import QuestionRecorder
from app.services.saving_menu import columns_of, with_names
from app.services.scenario_recorder import RECORDING_ENGINES
from app.services.waiting_recorder import WaitingRecorder
from app.services.task_inputs import prepare_recording, recording_candidates
from app.services.server_client import ServerClient, get_server_session, role_allows
from app.storage import db

# CloakBrowser hides the channel through which a page reports actions, so it has its own recorder.
RECORDERS = {**dict.fromkeys(RECORDING_ENGINES, QuestionRecorder), "cloakbrowser": WaitingRecorder}
NOT_RECORDED = "This browser engine does not support recording"


def full_address(text: str) -> str:
    """What people type into an address bar: "shop.com" means https, a local address means http."""
    text = text.strip()
    if not text or re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", text) or re.match(r"(about|data|file|javascript|mailto|blob):", text, re.I):
        return text
    host = urlsplit("//" + text).hostname or ""
    local = host == "localhost" or host.startswith(("127.", "192.168.", "10."))
    return ("http://" if local else "https://") + text


class RecorderBridge(QObject):
    changed = pyqtSignal()
    updated = pyqtSignal(object, object)
    finished = pyqtSignal(str)
    teamNote = pyqtSignal(str)  # from a worker thread to the message line
    saveFinished = pyqtSignal(object, str)
    taskSaved = pyqtSignal(str)  # the page of tasks shows the new one, whatever was chosen there before

    def __init__(self, operations, scenarios, state, parent=None):
        super().__init__(parent)
        self.operations, self.scenarios, self.state = operations, scenarios, state
        self._session = None
        self._saving = False
        self._active = False
        self._steps = []
        self._warnings = []
        self._status = "Ready to record"
        self._profile_name = ""
        self._start_url = ""
        self._stop = threading.Event()
        self._thread = None
        self._loop = None
        self._task = None
        self._ready = False
        self._words = {}
        self.updated.connect(self._updated)
        self.finished.connect(self._finished)
        self.teamNote.connect(self.state.notify)
        self.saveFinished.connect(self._save_finished)

    @staticmethod
    def _workspace(session):
        return (session.enabled, session.url, session.team_id, session.email) if session.enabled else (False,)

    @pyqtProperty(bool, notify=changed)
    def saving(self):
        return self._saving

    @pyqtProperty(bool, notify=changed)
    def active(self):
        return self._active

    @pyqtProperty(str, notify=changed)
    def status(self):
        return self._status

    @pyqtProperty(str, notify=changed)
    def profileName(self):  # noqa: N802
        return self._profile_name

    @pyqtProperty(str, notify=changed)
    def startUrl(self):  # noqa: N802
        return self._start_url

    @pyqtProperty(str, notify=changed)
    def preview(self):
        return json.dumps(self._steps, ensure_ascii=False, indent=2)

    @pyqtProperty(str, notify=changed)
    def warnings(self):
        return "\n".join(self._warnings)

    @pyqtProperty("QVariantList", notify=changed)
    def parameterCandidates(self):  # noqa: N802
        return recording_candidates(self._steps)

    @pyqtProperty("QVariantList", notify=changed)
    def recordedActions(self):  # noqa: N802
        labels = {"goto": "Open website", "click": "Click", "type": "Fill field",
                  "select_option": "Choose option", "set_checked": "Set checkbox",
                  "press": "Press key", "wait_for_load_state": "Wait for page", "answer_dialog": "Answer the site's question",
                  "extract_text": "Save from the page", "wait_element": "Wait until it appears", "write_file": "Write into the table",
                  "new_tab": "Open new tab", "switch_tab": "Switch tab", "close_tab": "Close tab"}
        return [{"number": index, "title": labels.get(step.get("action"), step.get("action", "")),
                 **self._detail(step)}
                for index, step in enumerate(self._steps[1:], 1)]

    @pyqtProperty("QVariantList", notify=changed)
    def savedColumns(self):  # noqa: N802
        return columns_of(self._steps)

    @pyqtSlot("QVariantList")
    def nameColumns(self, names):  # noqa: N802
        """Just before saving: while somebody types, nothing on the page is rebuilt."""
        if not self._active and not self._saving:
            self._steps = with_names(self._steps, [str(name) for name in names])

    @staticmethod
    def _detail(step):
        """`own`: words of the program, which are translated. Words of the site stay as they are."""
        if step.get("required_variable"):
            return {"own": True, "detail": f"From the profile variable {step['required_variable']}"}
        if step.get("action") == "answer_dialog":
            return {"own": True, "detail": {"accept": "OK", "dismiss": "Cancel"}.get(step.get("answer"), "")}
        if step.get("action") == "write_file":
            return {"own": False, "detail": str(step.get("filename") or "")}
        if step.get("format") == "table":
            return {"own": True, "detail": "The whole table"}
        label = str(step.get("field_label") or "")
        if label and step.get("action") in ("type", "select_option"):
            label += f": {step.get('value') or ''}"
        return {"own": False, "detail": (label or str(step.get("url") or step.get("value") or step.get("selector") or ""))[:200]}

    @pyqtProperty(bool, notify=changed)
    def hasDraft(self):  # noqa: N802
        return len(self._steps) > 1

    @pyqtSlot(object, object)
    def _updated(self, steps, warnings):
        self._steps, self._warnings = steps, warnings
        self._status = f"Recording: {max(0, len(steps) - 1)} steps"
        self.changed.emit()

    @pyqtSlot(str)
    def _finished(self, error):
        self._active = False
        self._status = error or "Recording stopped. Review and save your draft."
        self.changed.emit()

    @pyqtSlot(str, result=str)
    def recordingIssue(self, profile):
        account = self.operations.profiles._cached_account(profile)
        if not account:
            return "Choose a loaded profile"
        engine = account.get("_browser_engine") or account.get("browser_engine") or db.DEFAULT_BROWSER_ENGINE
        if engine not in RECORDERS:
            return NOT_RECORDED
        if not self.operations.profiles.actionState(profile).get("startAllowed"):
            return "Profile is unavailable or you do not have permission to start it"
        return ""

    @pyqtSlot("QVariantMap")
    def speak(self, words):
        """The menu inside a page speaks the language of the program."""
        self._words = {str(key): str(value) for key, value in dict(words).items()}

    @pyqtSlot(str, str)
    def start(self, profile, url):
        if self._active or self._saving or self.hasDraft:
            self.state.notify("Save or discard the current recording first")
            return
        try:
            session = get_server_session()
            if session.enabled and not self.scenarios._ensure_allowed("operator"):
                return
            url = full_address(url)
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Enter a website address, for example shop.com, without a login and password in it")
            account = (self.operations.profiles._cached_account(profile.strip()) if session.enabled else
                       next((a for a in db.db_get_accounts() if a["name"] == profile.strip()), None))
            if account is None:
                raise ValueError("Select an existing profile; wait for the profile list to load")
            engine = str(account.get("_browser_engine") or account.get("browser_engine") or db.DEFAULT_BROWSER_ENGINE)
            if engine not in RECORDERS:
                raise ValueError(NOT_RECORDED)
            account["browser_engine"] = engine
            self.operations._reserve([account["name"]])
        except Exception as exc:
            self.state.notify(str(exc))
            return
        self._session = session
        self._steps, self._warnings = [], []
        self._profile_name = account["name"]
        self._start_url = url.strip()
        self._active = True
        self._ready = False
        self._status = "Starting recording browser..."
        self._stop.clear()
        self.changed.emit()
        self._thread = threading.Thread(target=self._worker, args=(copy.deepcopy(account), url.strip(), copy.deepcopy(session)), name="scenario-recorder", daemon=True)
        self._thread.start()

    def _worker(self, account, url, session):
        error = ""
        client = ServerClient(session) if session.enabled else None
        profile_id = str(account.get("id") or "")
        locked = False
        shared = None
        heartbeat_stop = threading.Event()
        heartbeat_thread = None
        heartbeat_errors = []
        try:
            if client:
                context = client.request("GET", "/api/v1/auth/context")
                member = next((t for t in context.get("teams", []) if str(t.get("id")) == session.team_id), {})
                if not context.get("user", {}).get("is_superadmin") and not role_allows(member.get("role", ""), "operator"):
                    raise ValueError("Cloud operator permission required")
                fresh = next((a for a in self.operations.profiles._server_accounts(client)
                              if str(a.get("id")) == profile_id), None)
                if fresh is None or fresh["name"] != account["name"]:
                    raise ValueError("Cloud profile was removed or renamed; refresh the profile list")
                account = fresh
                if (account.get("_browser_engine") or account.get("browser_engine") or "camoufox") not in RECORDERS:
                    raise ValueError(NOT_RECORDED)
                if self._stop.is_set():
                    return
                client.lock_profile(profile_id)
                locked = True
                def renew():
                    while not heartbeat_stop.wait(40):
                        try:
                            client.heartbeat_profile_lock(profile_id)
                        except Exception:
                            heartbeat_errors.append("Recording stopped: cloud profile lock could not be renewed")
                            self._stop.set()
                            loop, task = self._loop, self._task
                            if not self._ready and loop is not None and task is not None and not loop.is_closed():
                                loop.call_soon_threadsafe(task.cancel)
                            return
                heartbeat_thread = threading.Thread(target=renew, daemon=True, name="recording-lock-heartbeat")
                heartbeat_thread.start()
                from app.services import team_sessions
                shared = team_sessions.begin(client, account, profile_id, self.teamNote.emit)
            asyncio.run(self._record(account, url))
        except asyncio.CancelledError:
            pass
        except ValueError as exc:
            error = str(exc)
        except Exception:
            error = "Recording failed. Check cloud access, the browser and connection; captured steps are retained."
        finally:
            self._loop = self._task = None
            heartbeat_stop.set()
            if heartbeat_thread:
                heartbeat_thread.join()
            if client and locked:
                if shared is not None:
                    shared.finish()
                try:
                    client.unlock_profile(profile_id)
                except Exception:
                    error = "Recording stopped, but cloud unlock failed. The lock will expire; captured steps are retained."
            self.operations._release([account["name"]])
            self.finished.emit(error or (heartbeat_errors[0] if heartbeat_errors else ""))

    async def _record(self, account, url):
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.current_task()
        if self._stop.is_set():
            return
        engine = str(account.get("_browser_engine") or account.get("browser_engine") or db.DEFAULT_BROWSER_ENGINE)
        settings = account.get(f"{engine}_settings") or {}
        if isinstance(settings, str):
            settings = json.loads(settings)
        browser = BrowserInterface(account["name"], proxy=account_proxy(account), browser_engine=engine,
                                   browser_settings={**settings, "headless": False}, keep_browser_open=False,
                                   storage_scope=account.get("_storage_scope"))
        browser.person_present = True
        recorder = RECORDERS[engine]()
        recorder.speak(self._words)
        recorder._on_change = lambda: self.updated.emit(*recorder.snapshot())
        try:
            await browser.start()
            if self._stop.is_set():
                return
            await recorder.attach(browser.page)
            try:
                await browser.page.goto(url, wait_until="domcontentloaded")
            except Exception as error:
                # Chrome 159 asks the person, in a window of its own, about a site without HTTPS. The answer opens it.
                if "ERR_BLOCKED_BY_CLIENT" not in str(error):
                    raise
            self._ready = True
            while not self._stop.is_set() and not browser.page.is_closed() and recorder.active:
                await asyncio.sleep(0.1)
        finally:
            try:
                await recorder.stop()
            finally:
                self.updated.emit(*recorder.snapshot())
                await browser.close(force=True)

    @pyqtSlot()
    def stop(self):
        if self._stop.is_set():
            return
        self._stop.set()
        loop, task = self._loop, self._task
        if not self._ready and loop is not None and task is not None and not loop.is_closed():
            loop.call_soon_threadsafe(task.cancel)
        if self._active:
            self._status = "Stopping recording..."
            self.changed.emit()

    @pyqtSlot()
    def discard(self):
        if self._active or self._saving:
            return
        self._session = None
        self._steps, self._warnings = [], []
        self._status = "Ready to record"
        self.changed.emit()

    @pyqtSlot(str)
    def save(self, name):
        self._save(name)

    @pyqtSlot(str, "QVariantList")
    def saveTask(self, name, fields):  # noqa: N802
        self._save(name, fields)

    def _save(self, name, fields=None):
        if self._active or self._saving or not self.hasDraft:
            return
        session = get_server_session()
        if self._session is not None and self._workspace(session) != self._workspace(self._session):
            self.state.notify("Switch back to the workspace where this recording was started to save it")
            return
        if session.enabled and not self.scenarios._ensure_allowed("manager"):
            return
        name = name.strip()
        if not name or len(name) > 100:
            self.state.notify("Enter a scenario name (1-100 characters)")
            return
        steps = copy.deepcopy(self._steps)
        as_task = fields is not None
        if as_task:
            try:
                steps = prepare_recording(steps, fields)
            except (ValueError, TypeError) as exc:
                self.state.notify(str(exc))
                return
        steps[0]["_recording_warnings"] = list(self._warnings)
        self._saving = True
        self._status = "Saving recording..."
        self.changed.emit()
        def worker():
            try:
                scenario_id = ""
                description = "Recorded browser actions. Review before replay."
                if session.enabled:
                    client = ServerClient(session)
                    if any(str(row.get("name") or "").casefold() == name.casefold() for row in client.scenarios()):
                        raise ValueError("That scenario already exists. Choose a new name.")
                    created = client.create_scenario({"name": name, "description": description, "definition": {"steps": steps}})
                    scenario_id = str(created["id"])
                else:
                    with db._STORAGE_LOCK:
                        if db.db_get_scenario(name) is not None:
                            raise ValueError("That scenario already exists. Choose a new name.")
                        db.db_save_scenario(name, steps, description)
                self.saveFinished.emit((session, db.Scenario(name, steps, description), scenario_id, as_task), "")
            except Exception as exc:
                self.saveFinished.emit(None, str(exc))
        self._thread = threading.Thread(target=worker, daemon=True, name="recording-save")
        self._thread.start()

    @pyqtSlot(object, str)
    def _save_finished(self, result, error):
        self._saving = False
        if error:
            self._status = "Save failed. Your draft is retained."
            self.changed.emit()
            self.state.notify(f"Cannot save recording: {error}")
            return
        session, scenario, scenario_id, as_task = result
        self.discard()
        if self._workspace(session) == self._workspace(get_server_session()):
            self.scenarios.refresh()
            if scenario_id:
                self.scenarios._server_scenario_ids[scenario.name] = scenario_id
            self.scenarios._set_selected(scenario)
            if as_task:
                self.taskSaved.emit(scenario.name)
            self.state.setPage("Tasks" if as_task else "Scenarios")
        self.state.notify(f"Recording saved: {scenario.name}")

    @pyqtSlot()
    def shutdown(self):
        already_stopping = self._stop.is_set()
        self._stop.set()
        loop, task = self._loop, self._task
        if not already_stopping and loop is not None and task is not None and not loop.is_closed():
            loop.call_soon_threadsafe(task.cancel)
        if self._thread is not None:
            self._thread.join(timeout=10)
