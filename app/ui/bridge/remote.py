"""Runs asked for from the team console, a schedule or a script.

This computer asks the server for work; nothing connects to it from outside. Off until the
person allows it here, separately for every account and team. The server gives a computer
only the launches of the person signed in on it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import platform
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.services.run_queue import TERMINAL
from app.services.server_client import ServerClient, ServerClientError, get_server_session
from app.storage import db
from app.version import APP_VERSION

LOGGER = logging.getLogger(__name__)
INTERVAL_MS = 15_000
CAPACITY = 20
MAX_FILES, MAX_RESULT = 20, 256 * 1024  # the same limits as on the server
PYTHON_TEXT = "This scenario needs approval: it runs Python code or takes data from that computer. Run it once in the application there, approve it, then repeat"


def _setting(session, name: str) -> str:
    place = json.dumps([session.url, session.team_id, session.email.lower()]).encode("utf-8")
    return f"remote_{name}:" + hashlib.sha256(place).hexdigest()[:32]


def device_id(session) -> str:
    """One id per computer and account: two people on one computer are two devices for the server."""
    secret = str(db.db_get_setting("remote_install_id") or "")
    if not secret:
        secret = uuid.uuid4().hex
        db.db_set_setting("remote_install_id", secret)
    return str(uuid.uuid5(uuid.UUID(hex=secret), f"{session.url}|{session.email.lower()}"))


def result_files(artifacts: str) -> Tuple[List[Dict[str, str]], str]:
    """What the run wrote with "write file" steps, and a note about anything that does not fit."""
    root = Path(artifacts) / "results"
    if not artifacts or not root.is_dir():
        return [], ""
    files, left, skipped = [], MAX_RESULT, []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        name = path.relative_to(root).as_posix()
        size = path.stat().st_size
        if len(files) == MAX_FILES or size > left or len(name) > 200:
            skipped.append(name)
            continue
        content = path.read_bytes().decode("utf-8", errors="ignore").replace("\x00", "")
        files.append({"name": name, "content": content})
        left -= size
    return files, f"Too large to send, look on the computer: {', '.join(skipped)}"[:500] if skipped else ""


class RemoteBridge(QObject):
    changed = pyqtSignal()
    _finished = pyqtSignal(object, object, str)

    def __init__(self, operations, scenarios, state, parent=None) -> None:
        super().__init__(parent)
        self._operations, self._scenarios, self._state = operations, scenarios, state
        self._busy = self._closed = False
        self._error = ""
        self._reports = json.loads(db.db_get_setting("remote_reports") or "{}")
        self._finished.connect(self._done)
        operations.changed.connect(self._collect)
        state.cloudChanged.connect(self._session_changed)
        self._timer = QTimer(self)
        self._timer.setInterval(INTERVAL_MS)
        self._timer.timeout.connect(self.poll)
        self._timer.start()
        self._collect()

    # ── settings ──

    @pyqtProperty(bool, notify=changed)
    def available(self) -> bool:
        return bool(get_server_session().enabled)

    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        session = get_server_session()
        return bool(session.enabled) and db.db_get_setting(_setting(session, "allowed")) == "true"

    @pyqtProperty(str, constant=True)
    def computer(self) -> str:
        return (platform.node() or "Computer")[:80]

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtSlot(bool)
    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        session = get_server_session()
        if session.enabled:
            db.db_set_setting(_setting(session, "allowed"), "true" if enabled else "false")
        self._error = ""
        self.changed.emit()
        self.poll()

    @pyqtProperty(bool, notify=changed)
    def sendsFiles(self) -> bool:  # noqa: N802
        return self.enabled and db.db_get_setting(_setting(get_server_session(), "files")) == "true"

    @pyqtSlot(bool)
    def setSendsFiles(self, enabled: bool) -> None:  # noqa: N802
        session = get_server_session()
        if session.enabled:
            db.db_set_setting(_setting(session, "files"), "true" if enabled else "false")
        self.changed.emit()

    def _session_changed(self) -> None:
        self._error = ""
        self.changed.emit()

    def shutdown(self) -> None:
        self._closed = True
        self._timer.stop()

    # ── results ──

    def _collect(self) -> None:
        """Remember what happened to every remote run; it is sent again until the server answers."""
        known, updated = self._reports, False
        for job in self._operations.queue.snapshot():
            remote = job.get("remote_id")
            if not remote or job["status"] not in (*TERMINAL, "running"):
                continue
            old = known.get(remote)
            if old is None or (old["status"] != job["status"] and old["status"] not in TERMINAL):
                known[remote] = {"workspace": job["workspace"], "status": job["status"], "error": str(job.get("error") or "")[:2000], "sent": False}
                if job["status"] in TERMINAL and job.get("artifacts"):
                    known[remote]["artifacts"] = str(job["artifacts"])
                updated = True
        if updated:
            self._save_reports()

    def _save_reports(self) -> None:
        # Sent results are kept while the queue still lists the run, so that it is not reported twice.
        listed = {job.get("remote_id") for job in self._operations.queue.snapshot()}
        self._reports = {key: row for key, row in self._reports.items() if not row["sent"] or key in listed}
        db.db_set_setting("remote_reports", json.dumps(self._reports))

    def _refuse(self, job: Dict[str, Any], reason: str) -> None:
        self._reports[job["id"]] = {"workspace": self._operations._workspace(), "status": "failed", "error": reason[:2000], "sent": False}

    # ── asking for work ──

    @pyqtSlot()
    def poll(self) -> None:
        session = get_server_session()
        if self._busy or self._closed or not session.enabled or not session.team_id:
            return
        workspace, queue = self._operations._workspace(), self._operations.queue
        reports = {key: dict(row) for key, row in self._reports.items() if row["workspace"] == workspace and not row["sent"]}
        allowed = self.enabled
        if not allowed and not reports:
            return
        jobs = [job for job in queue.snapshot() if job["status"] not in TERMINAL]
        mine = [job["remote_id"] for job in jobs if job.get("remote_id") and job["workspace"] == workspace]
        # A paused queue with other work in it is the person's decision: do not start that work for them.
        held = queue.paused and any(job["status"] == "queued" and not job.get("remote_id") for job in jobs)
        self._busy = True
        with_files = self.sendsFiles
        payload = {"device_id": device_id(session), "name": self.computer, "version": APP_VERSION, "accepting": allowed,
                   "capacity": 0 if held else max(0, CAPACITY - len(mine)), "active": [*mine, *(key for key in reports if key not in mine)]}
        threading.Thread(target=self._ask, args=(session, workspace, reports, payload, with_files), daemon=True, name="remote-runs").start()

    def _ask(self, session, workspace, reports, payload, with_files=False) -> None:
        result: Dict[str, Any] = {"workspace": workspace, "sent": [], "jobs": [], "cancel": [], "scenarios": [], "profiles": []}
        error = ""
        try:
            client = ServerClient(session)
            base = f"/api/v1/teams/{session.team_id}/remote"
            for key, row in reports.items():
                try:
                    self._report(client, f"{base}/jobs/{key}/report", {"device_id": payload["device_id"], "status": row["status"], "error": row["error"]}, row if with_files else {})
                except ServerClientError as exc:
                    if not str(exc).startswith("404"):
                        raise
                result["sent"].append((key, row["status"]))
            if payload["accepting"]:
                payload["active"] = [key for key in payload["active"] if key not in dict(result["sent"]) or reports[key]["status"] == "running"]
                answer = client.request("POST", f"{base}/poll", payload)
                result.update(jobs=answer["jobs"], cancel=answer["cancel"])
                if answer["jobs"]:
                    try:
                        result.update(scenarios=client.scenarios(), profiles=client.profiles())
                    except ServerClientError as exc:
                        result["unread"] = str(exc)
        except ServerClientError as exc:
            text = str(exc)
            error = ("The team server does not support remote runs yet" if text.startswith("404") else
                     "Your role in this team does not allow running scenarios" if text.startswith("403") else f"The server did not answer: {text}")
        except Exception as exc:
            LOGGER.exception("Remote runs failed")
            error = f"Remote runs failed: {type(exc).__name__}"
        self._finished.emit(result, session, error)

    @staticmethod
    def _report(client, path: str, body: Dict[str, Any], row: Dict[str, Any]) -> None:
        files: List[Dict[str, str]] = []
        if row.get("artifacts"):
            try:
                files, note = result_files(row["artifacts"])
            except OSError as exc:
                note = f"The result files could not be read: {type(exc).__name__}"
            body = {**body, "error": body["error"] or note}
        if files:
            try:
                client.request("POST", path, {**body, "files": files})
                return
            except ServerClientError as exc:
                # A server without this feature, or one with lower limits: the status matters more than the files.
                if not str(exc).startswith(("413", "422")):
                    raise
                body = {**body, "error": body["error"] or "The server did not accept the result files; they are on the computer"}
        client.request("POST", path, body)

    def _done(self, result, session, error) -> None:
        self._busy = False
        for key, status in result["sent"]:
            row = self._reports.get(key)
            if row and row["status"] == status:
                row["sent"] = True
        now = get_server_session()
        same = (now.url, now.team_id, now.email) == (session.url, session.team_id, session.email) and not self._closed
        for job in result["jobs"]:
            if not same:
                self._reports[job["id"]] = {"workspace": result["workspace"], "status": "failed", "error": "The computer switched to another team", "sent": False}
                continue
            try:
                self._accept(job, result)
            except Exception as exc:
                self._refuse(job, str(exc))
        if same:
            for job in self._operations.queue.snapshot():
                if job.get("remote_id") in result["cancel"] and job["status"] not in TERMINAL:
                    self._operations.cancel(job["id"])
        self._save_reports()
        if error != self._error:
            self._error = error
            self.changed.emit()

    def _accept(self, job: Dict[str, Any], result: Dict[str, Any]) -> None:
        if not self.enabled:
            raise ValueError("Remote runs were turned off on this computer")
        if result.get("unread"):
            raise ValueError("Could not read the scenario from the server: " + result["unread"])
        rows: List[Dict[str, Any]] = result["scenarios"]
        row = next((item for item in rows if item["id"] == job["scenario_id"]), None)
        profile = next((item for item in result["profiles"] if item["id"] == job["profile_id"]), None)
        if row is None or profile is None:
            raise ValueError("The scenario or the profile was deleted")
        steps = {str(item["name"]): (item.get("definition") or {}).get("steps") or [] for item in rows}
        scenario = db.Scenario(name=row["name"], steps=steps[row["name"]], description=str(row.get("description") or ""))
        problem = self._scenarios._validate_scenario(scenario)
        if problem:
            raise ValueError(problem)
        from app.services.python_script import script_bundle
        from app.services.task_inputs import input_fields, validate_inputs
        library = {str(item["name"]): {"steps": steps[str(item["name"])], "description": str(item.get("description") or "")} for item in rows}
        digest, _ = script_bundle(scenario.steps, library, True)
        if digest and not self._operations._python_approved(digest):
            raise ValueError(PYTHON_TEXT)
        spec = {"profile": profile["name"], "scenario": scenario.name, "workspace": self._operations._workspace(), "profile_id": profile["id"], "steps": scenario.steps,
                "description": scenario.description, "policy": "unchanged", "pool": "", "library": library, "debug": False, "remote_id": job["id"]}
        if input_fields(scenario.steps):
            spec["inputs"] = validate_inputs(scenario.steps, job["inputs"])
        queue = self._operations.queue
        queue.enqueue([spec], 0)
        if queue.paused:
            queue.configure(queue.parallelism, False)
