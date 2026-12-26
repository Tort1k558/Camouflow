"""Scenarios of a team are saved in the background.

Every change of a step sent the whole scenario and stopped the window until the server had answered; without a
connection the change was lost. Now a change counts at once on this computer, several quick ones go as one, and what
could not be sent is tried again until it is saved, at the latest when the program closes. When a colleague has changed
the same scenario in the meantime, both versions stay: theirs under its name, this one as a copy.
"""

from __future__ import annotations

import copy
import logging
import threading
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot

from app.services.server_client import ServerClient, ServerClientError
from app.storage.db import Scenario

LOGGER = logging.getLogger(__name__)
QUIET_MS = 500  # a step that is being dragged is not sent on its way
AGAIN_MS = 10_000
CHANGED = "Scenario was changed by"  # the words of the server


@dataclass(eq=False)
class Change:
    session: Any
    name: str
    steps: List[Dict[str, Any]]
    description: str


class BackgroundSave(QObject):
    finished = pyqtSignal(object, str)

    def __init__(self, parent: QObject, ids: Callable[[], Dict[str, str]], report: Callable[[str], None], saved: Callable[[], None],
                 conflict: Callable[[Change, str], None]) -> None:
        super().__init__(parent)
        self._ids, self._report, self._saved, self._conflict = ids, report, saved, conflict
        self._base: Dict[str, str] = {}  # which text on the server the person is editing
        self.epoch = 0  # a list that was asked for before a change must not be shown after it
        self._waiting: Dict[str, Change] = {}
        self._made: Dict[str, str] = {}  # created here and maybe not yet in the list that is read from the server
        self._sending = self._failed = False
        self.lock = threading.Lock()  # one request about scenarios at a time: an older text must not arrive later
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._send_next)
        self.finished.connect(self._finish)

    def remember(self, session: Any, name: str, steps: List[Dict[str, Any]], description: str) -> None:
        self.epoch += 1
        self._waiting[name] = Change(session, name, copy.deepcopy(steps or []), description or "")
        self._timer.start(QUIET_MS)

    def edited_from(self, name: str, revision: str) -> None:
        if name not in self._waiting:
            self._base[name] = revision

    def base_of(self, name: str) -> str:
        return self._base.get(name, "")

    def is_changed(self, name: str, revision: str) -> bool:
        """Whether a colleague has changed it since it was shown here, and nothing of this person waits."""
        return bool(revision) and name not in self._waiting and self._base.get(name, revision) not in ("", revision)

    def forget(self, name: str) -> Optional[Change]:
        """The scenario is renamed or deleted: its last change must not bring the old one back."""
        self.epoch += 1
        self._made.pop(name, None)
        self._base.pop(name, None)
        return self._waiting.pop(name, None)

    def over(self, scenarios: List[Scenario], session: Any) -> List[Scenario]:
        """The list of the server with the changes that it does not have yet."""
        own = {name: change for name, change in self._waiting.items() if change.session == session}
        found = [Scenario(name=item.name, steps=copy.deepcopy(own[item.name].steps), description=own[item.name].description) if item.name in own else item for item in scenarios]
        there = {item.name for item in scenarios}
        return found + [Scenario(name=name, steps=copy.deepcopy(change.steps), description=change.description) for name, change in own.items() if name not in there]

    def _send(self, change: Change) -> None:
        with self.lock:
            if self._waiting.get(change.name) is None:
                return  # deleted or renamed while this waited
            client = ServerClient(change.session)
            payload = {"name": change.name, "description": change.description, "definition": {"steps": change.steps}}
            identity = self._made.get(change.name) or self._ids().get(change.name)
            if identity:
                try:
                    based_on = self._base.get(change.name, "")
                    self._keep(change.name, client.update_scenario(identity, {**payload, **({"based_on": based_on} if based_on else {})}))
                    return
                except ServerClientError as error:
                    if not str(error).startswith("404"):
                        raise
                    # A colleague has deleted it in the meantime. The work of this person is kept.
            made = client.create_scenario(payload)
            self._made[change.name] = str(made.get("id") or "")
            self._keep(change.name, made)

    def _keep(self, name: str, answer: Any) -> None:
        self._base[name] = str((answer or {}).get("revision") or "") if isinstance(answer, dict) else ""

    def _send_next(self) -> None:
        if self._sending or not self._waiting:
            return
        change = next(iter(self._waiting.values()))
        self._sending = True

        def worker() -> None:
            problem = ""
            try:
                self._send(change)
            except Exception as error:
                problem = str(error) or type(error).__name__
            try:
                self.finished.emit(change, problem)
            except RuntimeError:
                pass  # the program is gone
        threading.Thread(target=worker, daemon=True, name="scenario-send").start()

    @pyqtSlot(object, str)
    def _finish(self, change: Change, problem: str) -> None:
        self._sending = False
        self.epoch += 1
        if problem.startswith("409") and CHANGED in problem:
            latest = self._waiting.pop(change.name, None) or change
            self._base.pop(change.name, None)
            self._conflict(latest, problem.partition(CHANGED)[2].strip() or "a colleague")
            self._timer.start(0)
            return
        if problem:
            LOGGER.warning("A scenario of the team was not saved: %s", problem)
            if not self._failed:
                self._report(f"Not saved to the team yet, trying again: {problem}")
            self._failed = True
            self._timer.start(AGAIN_MS)
            return
        if self._waiting.get(change.name) is change:
            del self._waiting[change.name]
        if self._waiting:
            if not self._timer.isActive():
                self._timer.start(0)
            return
        if self._failed:
            self._report("Saved to the team")
        self._failed = False
        self._saved()

    def flush(self, seconds: float = 8) -> bool:
        """Before the program closes: send what is left. Waits for the server no longer than this."""
        self._timer.stop()

        def worker() -> None:
            for name in list(self._waiting):
                change = self._waiting.get(name)
                if change is None:
                    continue
                try:
                    self._send(change)
                    if self._waiting.get(name) is change:
                        del self._waiting[name]
                except Exception as error:
                    LOGGER.warning("A scenario of the team was not saved before closing: %s", type(error).__name__)
        if self._waiting:
            thread = threading.Thread(target=worker, daemon=True, name="scenario-flush")
            thread.start()
            thread.join(seconds)
        return not self._waiting
