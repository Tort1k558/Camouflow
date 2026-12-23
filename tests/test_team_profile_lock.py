"""An open team profile stays taken while it is open and becomes free when the program closes."""
import time
from types import SimpleNamespace

import pytest

from app.ui.bridge.profiles import ProfilesBridge


class Client:
    def __init__(self, team, delay=0.0, broken=False):
        self.team, self.delay, self.broken, self.calls = team, delay, broken, []

    def heartbeat_profile_lock(self, profile_id, *, ttl_minutes):
        self.calls.append(("renew", profile_id))

    def stop_profile(self, profile_id):
        time.sleep(self.delay)
        if self.broken:
            raise RuntimeError("away")
        self.calls.append(("stop", profile_id))

    def unlock_profile(self, profile_id):
        self.calls.append(("unlock", profile_id))


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setattr(ProfilesBridge, "refresh", lambda self, *a: None)
    bridge = ProfilesBridge()
    yield bridge
    bridge._heartbeat_timer.stop()


def wait(condition):
    end = time.monotonic() + 3
    while not condition() and time.monotonic() < end:
        time.sleep(0.01)
    assert condition()


def test_the_lock_is_renewed_in_the_team_of_the_profile(bridge, monkeypatch):
    studio, other = Client("studio"), Client("other")
    monkeypatch.setattr(bridge, "_server_client", lambda: other)  # the person switched to another team
    bridge._live_server_profile_ids["Shop"] = "p1"
    bridge._live_server_clients["Shop"] = studio
    bridge._heartbeat_server_profiles()
    wait(lambda: studio.calls or other.calls)
    assert studio.calls == [("renew", "p1")] and other.calls == []


def test_closing_the_program_frees_every_profile(bridge):
    clients = {"Shop": Client("a", delay=0.2), "Mail": Client("b", broken=True)}
    for number, (name, client) in enumerate(clients.items()):
        bridge._live_server_profile_ids[name] = f"p{number}"
        bridge._live_server_clients[name] = client
        # The browser has closed, but the window's event loop is over and will not handle it.
        bridge._browser_threads[name] = SimpleNamespace(join=lambda timeout: None)
    bridge.shutdown()
    assert clients["Shop"].calls == [("stop", "p0"), ("unlock", "p0")]
    assert clients["Mail"].calls == [("unlock", "p1")]


def test_a_silent_server_does_not_hold_the_program(bridge, monkeypatch):
    monkeypatch.setattr(ProfilesBridge, "RELEASE_SECONDS", 0.3, raising=False)
    bridge._live_server_profile_ids["Shop"] = "p"
    bridge._live_server_clients["Shop"] = Client("a", delay=5)
    started = time.monotonic()
    bridge.shutdown()
    assert time.monotonic() - started < 2
