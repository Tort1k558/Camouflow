import threading
import time
from types import SimpleNamespace

import pytest

from app.services import proxy_health
from app.storage import db
from app.ui.bridge import proxies
from app.ui.bridge.proxies import ProxiesBridge


@pytest.mark.parametrize("error,reason", [
    ("Tunnel connection failed: 407 Proxy Authentication Required", "Wrong login or password"),
    ("Socket error: 0x02: Connection not allowed by ruleset", "Access refused: check login and payment"),
    ("timed out", "No answer in time"), ("[WinError 10061] refused", "Connection refused"),
    ("[Errno 11001] getaddrinfo failed", "Address not found"), ("[WinError 10054]", "Connection was closed"),
    ("Something new", "Something new"), ("", ""),
])
def test_failure_reasons(error, reason):
    assert ProxiesBridge._failure_reason({"error": error}) == reason


def test_missing_check_has_no_reason():
    assert ProxiesBridge._failure_reason(None) == ""


@pytest.fixture
def bridge(monkeypatch):
    pools = {"Main": {"proxies": [{"value": f"socks5://10.0.0.{i}:1080"} for i in range(20)]}}
    pools["Main"]["proxies"][0]["last_check"] = {"status": "ok"}
    stored, notes, done = {}, [], threading.Event()

    def note(text):
        notes.append(text)
        if "finished" in text or "failed" in text:
            done.set()

    target = SimpleNamespace(_load=lambda: pools, _save=lambda value: None, _is_quarantined=lambda entry: bool(entry.get("quarantine")),
                             _emit_message=note, refresh=lambda: None, _ensure_allowed=lambda role: True, PARALLEL_CHECKS=8,
                             _store_local_check=lambda pool, value, result: stored.__setitem__(value, result),
                             pools=pools, stored=stored, notes=notes, done=done)
    target._check_local = lambda wanted, quiet=False: ProxiesBridge._check_local(target, wanted, quiet)
    monkeypatch.setattr(proxies, "server_enabled", lambda: False)
    monkeypatch.setattr(proxies, "db", SimpleNamespace(_STORAGE_LOCK=db._STORAGE_LOCK))
    return target


def test_checks_overlap_but_stay_within_the_limit(bridge, monkeypatch):
    lock, running, peak = threading.Lock(), [0], [0]

    def probe(value, timeout_s):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        return True, 5, "", {"country": "Poland"}

    monkeypatch.setattr(proxy_health, "probe_proxy_endpoint", probe)
    bridge._check_local(lambda entry: True)
    assert bridge.done.wait(10)
    assert len(bridge.stored) == 20 and 1 < peak[0] <= 8
    assert bridge.notes[-1] == "Proxy check finished: 20 of 20 working"


def test_one_broken_proxy_does_not_stop_the_rest(bridge, monkeypatch):
    def probe(value, timeout_s):
        if value.endswith(".3:1080"):
            raise RuntimeError("boom")
        return True, 5, "", {}

    monkeypatch.setattr(proxy_health, "probe_proxy_endpoint", probe)
    bridge._check_local(lambda entry: True)
    assert bridge.done.wait(10)
    assert bridge.stored["socks5://10.0.0.3:1080"] == {"status": "fail", "error": "RuntimeError"}
    assert sum(result["status"] == "ok" for result in bridge.stored.values()) == 19


def test_only_new_proxies_are_checked_after_adding(bridge, monkeypatch):
    monkeypatch.setattr(proxy_health, "probe_proxy_endpoint", lambda value, timeout_s: (True, 5, "", {}))
    bridge.pools["Main"]["proxies"][1]["quarantine"] = True
    ProxiesBridge.checkUnchecked(bridge)
    assert bridge.done.wait(10)
    assert set(bridge.stored) == {f"socks5://10.0.0.{i}:1080" for i in range(2, 20)}
