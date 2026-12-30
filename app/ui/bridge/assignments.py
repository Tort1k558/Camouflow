"""Work given to this person in the team, and what colleagues did about it."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication

from app.services.server_client import ServerClient, ServerClientError, get_server_session

LOGGER = logging.getLogger(__name__)
CALM_MS, BUSY_MS = 30_000, 5_000
MANAGERS, WORKERS = ("manager", "admin", "owner"), ("operator", "manager", "admin", "owner")
STATES = {"ready": "To do", "in_progress": "In progress", "in_review": "In review", "completed": "Done", "canceled": "Cancelled"}
NOTICES = {"assigned": "{who} gave you an assignment", "review": "{who} sent work for review", "returned": "{who} sent an assignment back", "accepted": "{who} accepted your work",
           "canceled": "{who} cancelled an assignment", "comment": "{who} commented", "joined": "New person in the team", "launch_failed": "A run for your assignment failed"}
JOBS = {"waiting": "Waiting for this computer", "taken": "Queued", "running": "Running", "success": "Done", "failed": "Failed", "canceled": "Cancelled", "interrupted": "Interrupted", "expired": "Not taken in a day"}


def _moment(value: Any) -> str:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone().strftime("%d.%m %H:%M")
    except ValueError:
        return ""


def _late(value: Any) -> bool:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() < time.time()
    except ValueError:
        return False


class AssignmentsBridge(QObject):
    changed = pyqtSignal()
    _answer = pyqtSignal(object, object, object)

    def __init__(self, remote, state, parent=None) -> None:
        super().__init__(parent)
        self._remote, self._state = remote, state
        self._available = self._busy = self._loading = self._closed = False
        self._error, self._selected_id = "", ""
        self._me = self._role = ""
        self._items: List[Dict[str, Any]] = []
        self._notices: List[Dict[str, Any]] = []
        self._unread = 0
        self._detail: Dict[str, Any] = {}
        self._names: Dict[str, str] = {}
        self._people: List[Dict[str, str]] = []
        self._scenarios: List[Dict[str, str]] = []
        self._known: set[str] | None = None
        self._answer.connect(self._deliver)
        state.cloudChanged.connect(self._session_changed)
        self._place = self._session_place()
        self._timer = QTimer(self)
        self._timer.setInterval(CALM_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        QTimer.singleShot(1500, self.refresh)

    # ── for QML ──

    @pyqtProperty(bool, notify=changed)
    def available(self) -> bool:
        return self._available

    @pyqtProperty(int, notify=changed)
    def unread(self) -> int:
        return self._unread

    @pyqtProperty(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(str, notify=changed)
    def error(self) -> str:
        return self._error

    @pyqtProperty("QVariantList", notify=changed)
    def items(self) -> list:
        return [self._row(item) for item in self._items]

    @pyqtProperty("QVariantList", notify=changed)
    def notices(self) -> list:
        return [{"id": item["id"], "text": NOTICES.get(item["kind"], item["kind"]).format(who=self._name(item["actor_id"])), "title": item["title"], "when": _moment(item["created_at"]),
                 "assignment": item["assignment_id"] or ""} for item in self._notices if not item["read"]][:5]

    @pyqtProperty("QVariantMap", notify=changed)
    def selected(self) -> dict:
        item = self._detail
        if not item or item["id"] != self._selected_id:
            return {}
        manager, mine = self._role in MANAGERS, item["assignee_id"] == self._me
        status, active = item["status"], bool(item["activity"])
        write = mine or manager
        moves = []
        if write and not active:
            if status == "ready" and not item["scenario_id"]:
                moves.append({"to": "in_progress", "text": "Start"})
            if status == "in_progress" and item["proven"]:
                moves.append({"to": "in_review", "text": "Send for review"})
        if manager and status == "in_review":
            moves += [{"to": "completed", "text": "Accept"}, {"to": "in_progress", "text": "Send back"}]
        if manager and not active and status in ("ready", "in_progress", "in_review"):
            moves.append({"to": "canceled", "text": "Cancel assignment"})
        overview = item.get("overview") or {}
        scenario = next((row for row in overview.get("scenarios", []) if row["id"] == item["scenario_id"]), {})
        return {**self._row(item), "description": item["description"], "moves": moves, "canLaunch": bool(write and item["scenario_id"] and status in ("ready", "in_progress") and not active),
                "fixedProfile": bool(item["profile_id"]), "scenario": scenario.get("name", ""), "inputs": scenario.get("inputs", []),
                "profiles": [{"id": row["id"], "name": row["name"], "tag": "" if row["tag"] == "Default" else row["tag"]} for row in overview.get("profiles", [])],
                "results": [{"profile": row["profile"], "state": JOBS.get(row["status"], row["status"]), "bad": row["status"] in ("failed", "interrupted", "expired"), "good": row["status"] == "success",
                             "error": self._reason(row["error"])} for row in item.get("launches", [])],
                "comments": [{"who": self._name(row["user_id"]), "when": _moment(row["created_at"]), "body": row["body"]} for row in item.get("comments", [])]}

    def _row(self, item: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": item["id"], "title": item["title"], "status": item["status"], "running": bool(item["activity"]), "urgent": item["priority"] == "high",
                "state": "Running" if item["activity"] == "running" else "Needs help" if item["activity"] else STATES.get(item["status"], item["status"]),
                "due": _moment(item["due_at"]) if item["due_at"] else "", "late": bool(item["due_at"]) and _late(item["due_at"]), "person": "" if item["assignee_id"] == self._me else self._name(item["assignee_id"]) if item["assignee_id"] else "Nobody yet"}

    @staticmethod
    def _reason(error: str) -> str:
        text = str(error or "")
        if "already locked" in text:
            return "Another person has this profile open now"
        if "Proxy verification failed" in text:
            return text[text.index("Proxy verification failed"):]
        return text

    def _name(self, user_id: Any) -> str:
        return self._names.get(str(user_id or ""), "Someone")

    # ── loading ──

    @staticmethod
    def _session_place() -> tuple:
        session = get_server_session()
        return (session.url, session.team_id, session.email) if session.enabled else ()

    def _session_changed(self) -> None:
        place = self._session_place()
        if place != self._place:
            self._place, self._available, self._known = place, False, None
            self._items, self._notices, self._unread, self._detail, self._selected_id, self._error = [], [], 0, {}, "", ""
            self.changed.emit()
        self.refresh()

    def shutdown(self) -> None:
        self._closed = True
        self._timer.stop()

    def _run(self, work: Callable[[ServerClient, str], Any], done: Callable[[Any], None]) -> None:
        session, place = get_server_session(), self._session_place()

        def runner() -> None:
            try:
                result: Any = work(ServerClient(session), f"/api/v1/teams/{session.team_id}")
            except Exception as exc:
                if not isinstance(exc, ServerClientError):
                    LOGGER.exception("Assignments failed")
                result = exc
            self._answer.emit(place, result, done)

        threading.Thread(target=runner, daemon=True, name="assignments").start()

    def _deliver(self, place, result, done) -> None:
        if self._closed:
            return
        if place != self._session_place():
            self._loading = self._busy = False
            return
        done(result)

    @pyqtSlot()
    def refresh(self) -> None:
        session = get_server_session()
        if self._loading or self._closed or not session.enabled or not session.team_id:
            return
        self._loading, chosen = True, self._selected_id

        def work(client: ServerClient, base: str) -> dict:
            data = {"notices": client.request("GET", base + "/notices"), "context": client.context(), "members": client.team_members(), "items": client.request("GET", base + "/assignments?limit=100"), "team": session.team_id}
            if chosen:
                try:
                    data["detail"] = self._read(client, base, chosen)
                except ServerClientError as exc:
                    if not str(exc).startswith("404"):
                        raise
            return data
        self._run(work, self._loaded)

    @staticmethod
    def _read(client: ServerClient, base: str, assignment: str) -> dict:
        detail = client.request("GET", f"{base}/assignments/{assignment}")
        if detail["scenario_id"] and detail["status"] in ("ready", "in_progress"):
            try:
                detail["overview"] = client.request("GET", base + "/remote")
            except ServerClientError:
                pass  # a viewer may read the assignment but not start it
        return detail

    def _loaded(self, data) -> None:
        self._loading = False
        if isinstance(data, Exception):
            # An older server has no such pages; a lost connection keeps what is on the screen.
            if str(data).startswith("404"):
                self._available = False
            self.changed.emit()
            return
        self._me = str(data["context"]["user"]["id"])
        self._role = next((str(team["role"]) for team in data["context"]["teams"] if team["id"] == data["team"]), "")
        self._names = {row["user_id"]: row["full_name"] or row["email"].split("@")[0] for row in data["members"]}
        self._people = [{"id": row["user_id"], "name": self._names[row["user_id"]]} for row in data["members"] if row.get("role") in WORKERS]
        manager = self._role in MANAGERS
        open_ones = [item for item in data["items"] if item["status"] in ("ready", "in_progress", "in_review")]
        self._items = sorted((item for item in open_ones if manager or item["assignee_id"] == self._me),
                             key=lambda item: (item["assignee_id"] != self._me and item["status"] != "in_review", item["status"] == "in_review" and item["assignee_id"] == self._me, not item["due_at"], str(item["due_at"])))
        self._available, self._unread, self._notices = True, int(data["notices"]["unread"]), data["notices"]["items"]
        if self._selected_id and data.get("detail"):
            if data["detail"]["id"] == self._selected_id:
                self._detail = data["detail"]
        self._timer.setInterval(BUSY_MS if any(item["activity"] for item in self._items) or self._detail.get("activity") else CALM_MS)
        self._tell()
        self.changed.emit()

    def _tell(self) -> None:
        fresh = [item for item in self._notices if not item["read"]]
        known, self._known = self._known, {item["id"] for item in fresh}
        if known is None:
            return  # what waited before the start is shown by the number in the menu
        new = [item for item in fresh if item["id"] not in known]
        if new:
            text = NOTICES.get(new[0]["kind"], new[0]["kind"]).format(who=self._name(new[0]["actor_id"]))
            self._state.notify(f"{text}: {new[0]['title']}" + (f" (+{len(new) - 1})" if len(new) > 1 else ""))
            application = QApplication.instance()
            window = next(iter(application.topLevelWindows()), None) if isinstance(application, QApplication) else None
            if window is not None:
                window.alert(0)  # the taskbar button blinks until the window is opened

    # ── actions ──

    @pyqtSlot(str)
    def select(self, assignment: str) -> None:
        self._selected_id, self._error = str(assignment or ""), ""
        if self._detail.get("id") != self._selected_id:
            self._detail = {}
        self.changed.emit()
        if not self._selected_id:
            return
        unread = [item["id"] for item in self._notices if not item["read"] and item["assignment_id"] == self._selected_id]

        def work(client: ServerClient, base: str) -> dict:
            detail = self._read(client, base, assignment)
            if unread:
                client.request("POST", base + "/notices/read", {"ids": unread})
            return detail
        self._run(work, lambda result: self._changed_by(result, assignment))

    def _changed_by(self, result, assignment: str) -> None:
        self._busy = False
        if isinstance(result, Exception):
            text = str(result)
            self._error = "Someone changed this assignment. Look at it again" if text.startswith("409: Assignment changed") else text.partition(": ")[2] or text
        elif assignment == self._selected_id:
            self._detail = result
        self.changed.emit()
        self._loading = False
        self.refresh()

    def _act(self, work: Callable[[ServerClient, str, Dict[str, Any]], Any]) -> None:
        item = self._detail
        if self._busy or not item:
            return
        self._busy, self._error = True, ""
        self.changed.emit()

        def run(client: ServerClient, base: str) -> dict:
            work(client, f"{base}/assignments/{item['id']}", item)
            return self._read(client, base, item["id"])
        self._run(run, lambda result: self._changed_by(result, item["id"]))

    @pyqtSlot(str)
    def move(self, status: str) -> None:
        self._act(lambda client, path, item: client.request("POST", path + "/status", {"version": item["version"], "status": status}))

    @pyqtSlot(str)
    def comment(self, text: str) -> None:
        if text.strip():
            self._act(lambda client, path, item: client.request("POST", path + "/comments", {"body": text.strip()[:2000]}))

    @pyqtProperty(bool, notify=changed)
    def canGive(self) -> bool:  # noqa: N802
        return self._available and self._role in MANAGERS

    @pyqtProperty("QVariantList", notify=changed)
    def people(self) -> list:
        return self._people

    @pyqtProperty("QVariantList", notify=changed)
    def scenarios(self) -> list:
        return self._scenarios

    @pyqtSlot()
    def prepare(self) -> None:
        """Scenarios of the team for the window of a new assignment; without them it can still be given."""
        def done(result: Any) -> None:
            self._scenarios = [] if isinstance(result, Exception) else [{"id": row["id"], "name": row["name"]} for row in result]
            self.changed.emit()
        self._run(lambda client, base: client.request("GET", base + "/scenarios"), done)

    @pyqtSlot(str, str, str, str, int, bool)
    def give(self, title: str, details: str, person: str, scenario: str, days: int, urgent: bool) -> None:
        """days: 0 is today, a negative number is no date. The day ends in the time of this computer."""
        if self._busy or not self.canGive or not title.strip():
            return
        end = (datetime.now().astimezone() + timedelta(days=days)).replace(hour=23, minute=59, second=0, microsecond=0)
        body = {"title": title.strip()[:160], "description": details.strip()[:4000], "assignee_id": person or None, "scenario_id": scenario or None, "hosted_task_id": None, "profile_id": None,
                "priority": "high" if urgent else "normal", "due_at": end.isoformat() if days >= 0 else None}
        self._busy, self._error = True, ""
        self.changed.emit()

        def done(result: Any) -> None:
            if not isinstance(result, Exception):
                self._selected_id = str(result["id"])
                self._state.notify("Assignment created")
            self._changed_by(result, self._selected_id)

        self._run(lambda client, base: self._read(client, base, client.request("POST", base + "/assignments", body)["id"]), done)

    @pyqtProperty(bool, notify=changed)
    def runsHere(self) -> bool:  # noqa: N802
        return bool(self._remote.enabled)

    @pyqtSlot("QVariantList", "QVariantMap")
    def launch(self, profiles: list, inputs: dict) -> None:
        """The page asks first when this computer does not accept runs yet."""
        if not self._remote.enabled:
            self._remote.setEnabled(True)
        chosen = [] if self._detail.get("profile_id") else [str(item) for item in profiles]

        def work(client: ServerClient, path: str, item: Dict[str, Any]) -> None:
            client.request("POST", path + "/launch", {"version": item["version"], "profiles": chosen, "inputs": {str(key): str(value).strip() for key, value in dict(inputs).items()}})
        self._act(work)
        QTimer.singleShot(1500, self._remote.poll)

    @pyqtSlot()
    def readAll(self) -> None:  # noqa: N802
        self._run(lambda client, base: client.request("POST", base + "/notices/read", {}), lambda result: self.refresh())
