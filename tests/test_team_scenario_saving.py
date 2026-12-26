"""No change of a team's scenario is lost, whatever happens to the connection, the scenario or the program."""
import time

import pytest
from PyQt6.QtCore import QCoreApplication

from app.services.server_client import ServerClientError
from app.storage.db import Scenario
from app.ui.bridge import scenario_saving as module


class Server:
    def __init__(self):
        self.rows, self.down, self.requests, self.slow = {"7": {"name": "Shop", "definition": {"steps": []}}}, False, 0, 0.0

    def update_scenario(self, identity, payload):
        self._ask()
        if identity not in self.rows:
            raise ServerClientError("404: Scenario not found")
        payload = dict(payload)
        if payload.pop("based_on", "") not in ("", str(self.rows[identity])):
            raise ServerClientError("409: Scenario was changed by maria@studio.test")
        self.rows[identity] = payload
        return {"revision": str(payload)}

    def create_scenario(self, payload):
        self._ask()
        identity = f"n{len(self.rows)}"
        self.rows[identity] = payload
        return {"id": identity, "revision": str(payload)}

    def _ask(self):
        self.requests += 1
        time.sleep(self.slow)
        if self.down:
            raise ServerClientError("no connection")

    def steps(self, name="Shop"):
        return [row["definition"]["steps"] for row in self.rows.values() if row["name"] == name]


@pytest.fixture
def desk(monkeypatch):
    app = QCoreApplication.instance() or QCoreApplication([])
    server, told, read, both = Server(), [], [], []
    monkeypatch.setattr(module, "ServerClient", lambda session: server)
    monkeypatch.setattr(module, "QUIET_MS", 30)
    monkeypatch.setattr(module, "AGAIN_MS", 60)
    saver = module.BackgroundSave(app, lambda: {"Shop": "7"}, told.append, lambda: read.append(1), lambda change, who: both.append((change.steps, who)))

    def wait(until=lambda: not saver._waiting and not saver._sending, seconds=5):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            app.processEvents()
            time.sleep(0.005)
        return until()
    saver.server, saver.told, saver.read, saver.both, saver.wait = server, told, read, both, wait
    yield saver
    saver._waiting.clear()
    saver._timer.stop()
    wait(lambda: not saver._sending)


def test_quick_changes_go_as_one(desk):
    for number in range(20):
        desk.remember("s", "Shop", [{"n": number}], "")
    assert desk.over([Scenario("Shop", [], "")], "s")[0].steps == [{"n": 19}]  # counts at once
    assert desk.wait() and desk.server.steps() == [[{"n": 19}]] and desk.server.requests == 1 and desk.read == [1] and desk.told == []


def test_a_change_during_the_request_is_sent_after_it(desk):
    desk.server.slow = 0.2
    desk.remember("s", "Shop", [{"n": 1}], "")
    assert desk.wait(lambda: desk._sending)
    desk.remember("s", "Shop", [{"n": 2}], "")
    assert desk.wait() and desk.server.steps() == [[{"n": 2}]] and desk.server.requests == 2


def test_without_a_connection_it_is_tried_again(desk):
    desk.server.down = True
    desk.remember("s", "Shop", [{"n": 1}], "")
    assert desk.wait(lambda: desk.server.requests >= 3) and len(desk.told) == 1 and "trying again" in desk.told[0]
    assert desk.over([Scenario("Shop", [], "")], "s")[0].steps == [{"n": 1}]
    desk.server.down = False
    assert desk.wait() and desk.server.steps() == [[{"n": 1}]] and desk.told[-1] == "Saved to the team"


def test_a_new_scenario_is_created_once(desk):
    desk.server.slow = 0.1
    desk.remember("s", "New", [{"n": 1}], "")
    assert desk.wait(lambda: desk._sending)
    desk.remember("s", "New", [{"n": 2}], "")  # the list of the server does not have it yet
    assert desk.wait() and desk.server.steps("New") == [[{"n": 2}]]


def test_a_colleague_has_deleted_it(desk):
    desk.server.rows.clear()
    desk.remember("s", "Shop", [{"n": 5}], "")
    assert desk.wait() and desk.server.steps() == [[{"n": 5}]]


def test_a_deleted_or_renamed_one_does_not_come_back(desk):
    desk.remember("s", "Shop", [{"n": 5}], "")
    assert desk.forget("Shop").steps == [{"n": 5}]
    assert desk.wait(lambda: False, 0.2) is False and desk.server.requests == 0


def test_closing_sends_what_is_left_and_does_not_hang(desk):
    desk.remember("s", "Shop", [{"n": 8}], "")
    assert desk.flush() and desk.server.steps() == [[{"n": 8}]]
    desk.server.slow = 3
    desk.remember("s", "Shop", [{"n": 9}], "")
    began = time.monotonic()
    assert desk.flush(0.3) is False and time.monotonic() - began < 1


def test_another_team_does_not_see_it(desk):
    desk.remember("s", "Shop", [{"n": 1}], "")
    assert desk.over([Scenario("Shop", [], "")], "other")[0].steps == []


def test_a_colleague_was_faster(desk):
    desk.edited_from("Shop", str(desk.server.rows["7"]))
    desk.server.rows["7"] = {"name": "Shop", "definition": {"steps": [{"n": "theirs"}]}}
    desk.remember("s", "Shop", [{"n": "mine"}], "")
    assert desk.wait() and desk.both == [([{"n": "mine"}], "maria@studio.test")]
    assert desk.server.steps() == [[{"n": "theirs"}]] and desk.told == []


def test_own_changes_in_a_row_are_no_conflict(desk):
    desk.edited_from("Shop", str(desk.server.rows["7"]))
    for number in range(3):
        desk.remember("s", "Shop", [{"n": number}], "")
        assert desk.wait()
    assert desk.server.steps() == [[{"n": 2}]] and desk.both == []
    now = str(desk.server.rows["7"])
    assert not desk.is_changed("Shop", now) and desk.is_changed("Shop", "another") and not desk.is_changed("Shop", "")
