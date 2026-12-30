"""Assignments in the app: what is shown, what may be pressed, and what a stale answer must not do."""
import copy
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from app.services.server_client import ServerClientError, ServerSession
from app.ui.bridge import assignments as module


class State(QObject):
    cloudChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.said = []

    def notify(self, text):
        self.said.append(text)


def assignment(**changes):
    return {"id": "a1", "title": "Check shops", "description": "", "status": "ready", "activity": "", "priority": "normal", "due_at": None, "assignee_id": "me", "created_by": "boss", "scenario_id": "s1",
            "profile_id": None, "proven": False, "version": 1, "launches": [], "comments": [], **changes}


def notice(key, kind="assigned"):
    return {"id": key, "kind": kind, "title": "Check shops", "actor_id": "boss", "assignment_id": "a1", "created_at": "2026-12-24T08:00:00Z", "read": False}


@pytest.fixture
def kit(monkeypatch):
    app = QApplication.instance() or QApplication([])
    server = SimpleNamespace(role="operator", rows=[assignment()], notices=[notice("n1")], calls=[], fail={}, session=ServerSession(True, "https://s.test", "t", "r", "team", "me@test.local"), wait=[], hold=False)

    class Client:
        def __init__(self, session):
            self.team = session.team_id

        def context(self):
            return {"user": {"id": "me"}, "teams": [{"id": self.team, "role": server.role}]}

        def team_members(self):
            return [{"user_id": "boss", "full_name": "Maria", "email": "m@x", "role": "owner"}, {"user_id": "me", "full_name": "", "email": "me@test.local", "role": "operator"}, {"user_id": "eye", "full_name": "Vera", "email": "v@x", "role": "viewer"}]

        def request(self, method, path, payload=None):
            short = path.split("/teams/")[1].split("/", 1)[1]
            server.calls.append((method, short, copy.deepcopy(payload)))
            for part, text in server.fail.items():
                if part in short:
                    raise ServerClientError(text)
            if short == "notices":
                return {"unread": len(server.notices), "items": copy.deepcopy(server.notices)}
            if short.startswith("assignments?"):
                return copy.deepcopy(server.rows)
            if short == "remote":
                return {"scenarios": [{"id": "s1", "name": "Watch", "inputs": [{"name": "url", "label": "Address"}]}], "profiles": [{"id": "p1", "name": "Shop", "tag": "Default"}]}
            if short == "scenarios":
                return [{"id": "s1", "name": "Watch", "definition": {}}]
            if (method, short) == ("POST", "assignments"):
                server.rows.append(assignment(id="new", **payload))
                return {"id": "new"}
            if method == "GET":
                return copy.deepcopy(next(row for row in server.rows if row["id"] == short.split("/")[1]))
            return {}

    def thread(target, **_):
        return SimpleNamespace(start=lambda: server.wait.append(target) if server.hold else target())
    monkeypatch.setattr(module, "ServerClient", Client)
    monkeypatch.setattr(module, "get_server_session", lambda: server.session)
    monkeypatch.setattr(module.threading, "Thread", thread)
    remote = SimpleNamespace(enabled=False, polled=0)
    remote.setEnabled = lambda value: setattr(remote, "enabled", value)
    remote.poll = lambda: None
    state = State()
    bridge = module.AssignmentsBridge(remote, state)
    bridge._timer.stop()
    return SimpleNamespace(app=app, server=server, bridge=bridge, state=state, remote=remote)


def test_only_open_work_of_this_person_is_listed_and_a_manager_sees_the_whole_team(kit):
    kit.server.rows = [assignment(), assignment(id="a2", assignee_id="other"), assignment(id="a3", status="completed"), assignment(id="a4", assignee_id="other", status="in_review")]
    kit.bridge.refresh()
    assert kit.bridge.available and kit.bridge.unread == 1 and [row["id"] for row in kit.bridge.items] == ["a1"]
    kit.server.role = "manager"
    kit.bridge.refresh()
    assert [row["id"] for row in kit.bridge.items] == ["a1", "a4", "a2"]  # own work, then what waits for a decision, then the rest


def test_only_new_notices_are_announced(kit):
    kit.bridge.refresh()
    assert kit.state.said == []  # it waited before the start: the number in the menu is enough
    kit.server.notices.insert(0, notice("n2", "comment"))
    kit.bridge.refresh()
    kit.bridge.refresh()
    assert kit.state.said == ["Maria commented: Check shops"]


def test_start_sends_the_choice_and_opening_reads_the_notice(kit):
    kit.bridge.refresh()
    kit.bridge.select("a1")
    item = kit.bridge.selected
    assert item["canLaunch"] and item["scenario"] == "Watch" and item["inputs"][0]["label"] == "Address" and item["profiles"][0]["tag"] == "" and item["moves"] == []
    assert ("POST", "notices/read", {"ids": ["n1"]}) in kit.server.calls
    kit.bridge.launch(["p1"], {"url": " https://a.example "})
    assert kit.remote.enabled and ("POST", "assignments/a1/launch", {"version": 1, "profiles": ["p1"], "inputs": {"url": "https://a.example"}}) in kit.server.calls


@pytest.mark.parametrize("role, changes, moves, launch", [
    ("operator", {"status": "in_progress"}, [], True), ("operator", {"status": "in_progress", "proven": True}, ["in_review"], True), ("operator", {"status": "in_progress", "activity": "running"}, [], False),
    ("operator", {"status": "in_review", "proven": True}, [], False), ("manager", {"status": "in_review", "proven": True}, ["completed", "in_progress", "canceled"], False),
    ("operator", {"scenario_id": None, "proven": True}, ["in_progress"], False)])
def test_buttons_match_what_the_server_allows(kit, role, changes, moves, launch):
    kit.server.role, kit.server.rows = role, [assignment(**changes)]
    kit.bridge.refresh()
    kit.bridge.select("a1")
    assert [row["to"] for row in kit.bridge.selected["moves"]] == moves and kit.bridge.selected["canLaunch"] is launch


def test_reasons_and_refusals_are_in_words(kit):
    kit.server.rows = [assignment(status="in_progress", launches=[{"profile": "Shop", "status": "failed", "error": "409: Profile already locked"}])]
    kit.bridge.refresh()
    kit.bridge.select("a1")
    assert "Another person" in kit.bridge.selected["results"][0]["error"] and kit.bridge.selected["results"][0]["bad"]
    kit.server.fail = {"launch": "409: Assignment changed; refresh before saving"}
    kit.bridge.launch(["p1"], {})
    assert "Look at it again" in kit.bridge.error and not kit.bridge.busy
    kit.server.fail = {"comments": "429: Assignment comment limit reached (200)"}
    kit.bridge.comment("hello")
    assert kit.bridge.error == "Assignment comment limit reached (200)"


def test_an_answer_of_the_previous_team_is_dropped(kit):
    kit.bridge.refresh()
    kit.server.hold = True
    kit.bridge.refresh()
    kit.server.session = ServerSession(True, "https://s.test", "t", "r", "other-team", "me@test.local")
    kit.server.wait.pop()()
    assert not kit.bridge._loading
    kit.server.hold, kit.server.rows, kit.server.notices = False, [], []
    kit.state.cloudChanged.emit()
    assert kit.bridge.items == [] and kit.bridge.unread == 0


def test_an_older_server_hides_the_page(kit):
    kit.server.fail = {"notices": "404: Not Found"}
    kit.bridge.refresh()
    assert not kit.bridge.available


def test_a_manager_gives_work_and_sees_it_at_once(kit):
    kit.server.role = "manager"
    kit.bridge.refresh()
    kit.bridge.prepare()
    assert [row["name"] for row in kit.bridge.people] == ["Maria", "me"]  # a viewer cannot be given work
    assert kit.bridge.scenarios == [{"id": "s1", "name": "Watch"}]
    kit.bridge.give("  Check prices ", "", "me", "s1", 1, True)
    sent = next(body for method, path, body in kit.server.calls if (method, path) == ("POST", "assignments"))
    assert sent["title"] == "Check prices" and sent["assignee_id"] == "me" and sent["scenario_id"] == "s1" and sent["priority"] == "high"
    due = module.datetime.fromisoformat(sent["due_at"])
    assert due.tzinfo is not None and due.date() == module.datetime.now().date() + module.timedelta(days=1)
    assert kit.bridge.selected["title"] == "Check prices" and "Assignment created" in kit.state.said and not kit.bridge.busy


def test_work_without_a_person_or_a_date(kit):
    kit.server.role = "admin"
    kit.bridge.refresh()
    kit.bridge.give("Think", "", "", "", -1, False)
    sent = next(body for method, path, body in kit.server.calls if (method, path) == ("POST", "assignments"))
    assert sent["assignee_id"] is None and sent["scenario_id"] is None and sent["due_at"] is None
    assert kit.bridge.selected["person"] == "Nobody yet"


@pytest.mark.parametrize("role, title", [("operator", "Work"), ("viewer", "Work"), ("manager", "   ")])
def test_nothing_is_given_without_the_right_or_a_title(kit, role, title):
    kit.server.role = role
    kit.bridge.refresh()
    kit.bridge.give(title, "", "", "", 0, False)
    assert not any(call[:2] == ("POST", "assignments") for call in kit.server.calls)


def test_a_refusal_is_told_and_the_page_works_on(kit):
    kit.server.role, kit.server.fail = "manager", {}
    kit.bridge.refresh()
    kit.server.fail = {"assignments": "422: Assignee must be an active team operator or manager"}
    kit.bridge.give("Work", "", "me", "", 0, False)
    assert kit.bridge.error == "Assignee must be an active team operator or manager" and not kit.bridge.busy


def test_every_word_of_the_page_is_translated():
    import json
    from pathlib import Path

    from app.ui import language
    catalog = language.Catalog(json.loads((Path(module.__file__).parents[2] / "qml/i18n/ru.json").read_text(encoding="utf-8")))
    words = [*module.STATES.values(), *module.JOBS.values(), *[text.format(who="Ivan") for text in module.NOTICES.values()], "Send for review", "Send back", "Accept", "Cancel assignment", "Nobody yet", "Someone"]
    assert [word for word in words if not any("а" <= letter <= "я" for letter in catalog.message(word).lower())] == []
