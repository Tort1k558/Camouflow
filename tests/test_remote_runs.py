"""The computer side of remote launches: consent, safety and results that are not lost."""
import copy
import json
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

from app.services.server_client import ServerClientError, ServerSession
from app.ui.bridge import remote as module


class Queue:
    def __init__(self):
        self.jobs, self.paused, self.parallelism = [], True, 1

    def snapshot(self):
        return copy.deepcopy(self.jobs)

    def enqueue(self, specs, due):
        self.jobs += [{**spec, "id": f"local-{len(self.jobs)}", "status": "queued", "error": ""} for spec in specs]

    def configure(self, parallelism, paused):
        self.paused = paused


class Operations(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.queue, self.approved, self.canceled = Queue(), False, []

    def _workspace(self):
        return "https://s.test|team"

    def _python_approved(self, digest):
        return self.approved

    def cancel(self, job_id):
        self.canceled.append(job_id)


class State(QObject):
    cloudChanged = pyqtSignal()


@pytest.fixture
def kit(monkeypatch):
    app = QApplication.instance() or QApplication([])
    settings, calls = {}, []
    server = SimpleNamespace(jobs=[], cancel=[], fail="", calls=calls, session=ServerSession(True, "https://s.test", "t", "r", "team", "a@test.local"),
                             scenarios=[{"id": "s1", "name": "Watch", "definition": {"steps": [{"action": "start", "tag": "Start", "_required_inputs": ["url"]}, {"action": "end", "tag": "End"}]}}],
                             profiles=[{"id": "p1", "name": "Shop"}])

    class Client:
        def __init__(self, session):
            pass

        def scenarios(self):
            return server.scenarios

        def profiles(self):
            return server.profiles

        def request(self, method, path, payload):
            if server.fail:
                raise ServerClientError(server.fail)
            calls.append((path.rsplit("/remote/", 1)[1], copy.deepcopy(payload)))
            if path.endswith("/poll"):
                jobs, server.jobs = server.jobs, []
                return {"jobs": jobs if payload["accepting"] and payload["capacity"] else [], "cancel": server.cancel}
            return {}

    monkeypatch.setattr(module, "ServerClient", Client)
    monkeypatch.setattr(module, "get_server_session", lambda: server.session)
    monkeypatch.setattr(module.db, "db_get_setting", settings.get)
    monkeypatch.setattr(module.db, "db_set_setting", settings.__setitem__)
    monkeypatch.setattr(module.threading, "Thread", lambda target, args, **_: SimpleNamespace(start=lambda: target(*args)))
    operations = Operations()
    scenarios = SimpleNamespace(_validate_scenario=lambda scenario: "")

    def bridge():
        made = module.RemoteBridge(operations, scenarios, State())
        made._timer.stop()
        return made
    server.job = {"id": "r1", "scenario_id": "s1", "profile_id": "p1", "scenario": "Watch", "profile": "Shop", "inputs": {"url": "https://a.example"}}
    return SimpleNamespace(app=app, server=server, operations=operations, queue=operations.queue, settings=settings, bridge=bridge)


def reports(kit):
    return [(path.split("/")[1], body["status"], body["error"]) for path, body in kit.server.calls if path.endswith("/report")]


def test_nothing_is_asked_without_consent(kit):
    remote = kit.bridge()
    kit.server.jobs = [kit.server.job]
    remote.poll()
    assert kit.server.calls == [] and not remote.enabled
    remote.setEnabled(True)
    assert remote.enabled and kit.queue.jobs[0]["inputs"] == {"url": "https://a.example"} and kit.queue.paused is False
    kit.server.session = ServerSession(True, "https://s.test", "t", "r", "team", "b@test.local")
    assert not remote.enabled  # another person on this computer decides for himself


def test_a_result_survives_a_lost_connection_and_a_restart(kit):
    remote = kit.bridge()
    kit.server.jobs = [kit.server.job]
    remote.setEnabled(True)
    kit.queue.jobs[0]["status"] = "running"
    kit.operations.changed.emit()
    remote.poll()
    assert reports(kit) == [("r1", "running", "")]
    kit.server.fail = "timed out"
    kit.queue.jobs[0].update(status="failed", error="No button")
    kit.operations.changed.emit()
    kit.queue.jobs.clear()  # Clear finished
    remote.poll()
    assert "did not answer" in remote.error
    kit.server.fail = ""
    again = kit.bridge()
    again.poll()
    again.poll()
    assert reports(kit) == [("r1", "running", ""), ("r1", "failed", "No button")] and json.loads(kit.settings["remote_reports"]) == {}


def test_unapproved_python_and_missing_things_are_refused_with_a_reason(kit, monkeypatch):
    remote = kit.bridge()
    from app.services import python_script
    monkeypatch.setattr(python_script, "script_bundle", lambda steps, library, team=False: ("digest", "code"))
    kit.server.jobs = [kit.server.job, {**kit.server.job, "id": "r2", "profile_id": "gone"}]
    remote.setEnabled(True)
    remote.poll()
    said = {key: text for key, _, text in reports(kit)}
    assert "Python" in said["r1"] and "deleted" in said["r2"] and kit.queue.jobs == []
    kit.operations.approved = True
    kit.server.jobs = [{**kit.server.job, "id": "r3"}]
    remote.poll()
    assert kit.queue.jobs[0]["remote_id"] == "r3"


def test_a_paused_queue_with_other_work_is_not_started(kit):
    kit.queue.jobs = [{"id": "x", "status": "queued", "workspace": "local", "error": ""}]
    remote = kit.bridge()
    kit.server.jobs = [kit.server.job]
    remote.setEnabled(True)
    assert kit.server.calls[0][1]["capacity"] == 0 and kit.queue.paused and len(kit.queue.jobs) == 1


def test_cancel_and_active_runs(kit):
    remote = kit.bridge()
    kit.server.jobs = [kit.server.job]
    remote.setEnabled(True)
    kit.server.cancel = ["r1"]
    remote.poll()
    assert kit.server.calls[-1][1]["active"] == ["r1"] and kit.operations.canceled == ["local-0"]


@pytest.mark.parametrize("answer, text", [("404: Not Found", "does not support"), ("403: Insufficient permissions", "role"), ("timed out", "did not answer")])
def test_problems_are_said_in_words(kit, answer, text):
    remote = kit.bridge()
    kit.server.fail = answer
    remote.setEnabled(True)
    assert text in remote.error
