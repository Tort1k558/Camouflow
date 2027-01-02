"""The question comes before anything is opened, once for an address, and never for many profiles at once."""
import asyncio
import threading
import time
from types import SimpleNamespace

import pytest

from app.storage import profile_history as H
from app.ui.bridge import shared_ip as module
from app.ui.bridge.shared_ip import SharedIpBridge, ago

HERE = "PL \u00b7 203.0.113.2"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    settings, told = {}, []
    monkeypatch.setattr(module, "db_get_setting", settings.get)
    monkeypatch.setattr(module, "db_set_setting", settings.__setitem__)
    monkeypatch.setattr(module.db, "profile_storage_to_read", lambda name, scope: tmp_path / name)
    H.write(tmp_path / "Fox", "open", exit=HERE)
    H.write(tmp_path / "Far", "open", exit="PL \u00b7 203.0.113.9")
    H.write(tmp_path / "Shop", "open", exit=HERE)
    profiles = SimpleNamespace(_accounts_cache=[{"name": name} for name in ("Shop", "Fox", "Far")], _live_browsers={}, _render_accounts=lambda: None, _live_server_clients={}, _live_server_profile_ids={})
    bridge = SharedIpBridge(SimpleNamespace(notify=told.append), profiles)
    return SimpleNamespace(bridge=bridge, settings=settings, told=told, folder=tmp_path)


def open_it(desk, answer=None, remember=False, many=False, seen=HERE, stop=False):
    browser, stopped, asked = SimpleNamespace(), threading.Event(), []
    desk.bridge._profiles._live_browsers["Shop"] = browser
    desk.bridge.watch("Shop", browser, stopped, many)

    async def run():
        task = asyncio.create_task(browser.before_opening(seen))
        for _ in range(100):
            await asyncio.sleep(0.01)
            if task.done():
                break
            if desk.bridge.question and not asked:
                asked.append(desk.bridge.question)
                stopped.set() if stop else desk.bridge.answer(answer, remember)
        return await task
    return asyncio.run(run()), asked, getattr(browser, "exit_shared_with", "")


def test_it_asks_and_obeys(desk):
    opened, asked, shared = open_it(desk, answer=False)
    assert not opened and shared == "Fox" and asked == [{"name": "Shop", "exit": HERE, "others": [{"name": "Fox", "when": "less than an hour ago"}], "direct": False}]
    assert open_it(desk, answer=True)[0] and len(open_it(desk, answer=True, remember=True)[1]) == 1
    opened, asked, shared = open_it(desk)
    assert opened and asked == [] and shared == "Fox"  # remembered, but still marked


def test_no_question_without_a_reason(desk):
    assert open_it(desk, seen="PL \u00b7 198.51.100.1") == (True, [], "") and open_it(desk, seen="") == (True, [], "") and open_it(desk, seen="PL") == (True, [], "")
    desk.bridge.setEnabled(False)
    assert open_it(desk) == (True, [], "Fox")


def test_many_profiles_are_only_marked(desk):
    assert open_it(desk, many=True) == (True, [], "Fox") and desk.told == ["Shop has the same IP as: Fox"]


def test_stopping_closes_the_question(desk):
    opened, asked, _ = open_it(desk, stop=True)
    assert not opened and asked and desk.bridge.question == {}


def test_old_visits_do_not_count(desk, monkeypatch):
    monkeypatch.setattr(module.time, "time", lambda now=time.time(): now + 31 * 86400)
    assert open_it(desk) == (True, [], "")


def test_words():
    assert [ago(value) for value in (60, 7200, 47 * 3600, 5 * 86400)] == ["less than an hour ago", "2 hours ago", "47 hours ago", "5 days ago"]


def test_a_changed_ip_is_looked_at_again(desk):
    def during(new):
        browser, seen = SimpleNamespace(), []
        desk.bridge.watch("Shop", browser, threading.Event(), False)

        async def run():
            task = asyncio.create_task(browser.before_opening(HERE))
            for _ in range(100):
                await asyncio.sleep(0.01)
                question = desk.bridge.question
                if question and question["exit"] not in seen:
                    seen.append(question["exit"])
                    if len(seen) == 1:
                        browser.exit_changed_to = new
                    else:
                        desk.bridge.answer(False, False)
                if task.done():
                    break
            return await task
        return asyncio.run(run()), seen, browser.exit_shared_with
    assert during("PL \u00b7 198.51.100.7") == (True, [HERE], "") and desk.bridge.question == {}  # clean: it opens by itself
    assert during("PL \u00b7 203.0.113.9") == (False, [HERE, "PL \u00b7 203.0.113.9"], "Far")  # taken, too: it asks about the new one


def in_a_team(desk, client, seen="DE \u00b7 198.51.100.20"):
    ready = []
    browser = SimpleNamespace(add_ready_callback=ready.append, _proxy_service=SimpleNamespace(exit_seen=lambda: seen))
    desk.bridge.watch("Shop", browser, threading.Event(), True, client, "id1")
    assert asyncio.run(browser.before_opening(seen))
    ready[0]()
    time.sleep(0.05)
    return browser.exit_shared_with


def test_colleagues_on_other_computers(desk):
    told, now = [], __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    rows = [{"name": "Market", "by": "ivan@studio.test", "last": now.isoformat()}, {"name": "Own", "by": "Anna@studio.test", "last": now.replace(tzinfo=None).isoformat()}, {"name": "", "by": "", "last": now.isoformat()}]
    client = SimpleNamespace(session=SimpleNamespace(email="anna@studio.test"), exit_used_by=lambda profile, ip: rows, tell_exit=lambda *values: told.append(values))
    assert in_a_team(desk, client) == "Market (ivan@studio.test), Own, a profile that you do not see"
    assert told == [("id1", "198.51.100.20", "DE")]
    rows[:] = [{"name": "Fox", "by": "ivan@studio.test", "last": now.isoformat()}]
    assert in_a_team(desk, client, HERE) == "Fox"  # known here, too: named once


def test_an_older_or_slow_server_does_not_stop_the_start(desk, monkeypatch):
    def fail(*_):
        raise RuntimeError("404")
    client = SimpleNamespace(session=None, exit_used_by=fail, tell_exit=fail)
    assert in_a_team(desk, client) == "" and in_a_team(desk, client, HERE) == "Fox"
    monkeypatch.setattr(module, "TEAM_SECONDS", 0.05)
    started = time.monotonic()
    assert in_a_team(desk, SimpleNamespace(session=None, exit_used_by=lambda *_: time.sleep(0.4) or [], tell_exit=fail)) == "" and time.monotonic() - started < 2


def test_without_a_proxy_it_asks_once_and_tells_nobody(desk):
    def refuse(*_):
        raise AssertionError("the address of the computer left it")
    client = SimpleNamespace(session=None, exit_used_by=refuse, tell_exit=refuse)

    def start(many=False):
        browser, asked = SimpleNamespace(_proxy_config=None, add_ready_callback=refuse), []
        desk.bridge.watch("Shop", browser, threading.Event(), many, client, "id1")

        async def run():
            task = asyncio.create_task(browser.before_opening(HERE))
            for _ in range(100):
                await asyncio.sleep(0.01)
                if desk.bridge.question and not asked:
                    asked.append(desk.bridge.question)
                    desk.bridge.answer(True, False)
                if task.done():
                    break
            return await task
        return asyncio.run(run()), asked, browser.exit_shared_with
    assert start(many=True) == (True, [], "Fox") and desk.told == []
    opened, asked, _ = start()
    assert opened and asked[0]["direct"] is True and asked[0]["others"][0]["name"] == "Fox"
    assert start() == (True, [], "Fox")  # not asked again, still marked


def test_choosing_a_proxy_waits_until_the_profile_is_free(desk):
    from PyQt6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    pages, wanted, live = [], [], desk.bridge._profiles._live_browsers
    desk.bridge._state.setPage = pages.append
    desk.bridge.settingsWanted.connect(wanted.append)
    asked = {"name": "Shop", "exit": HERE, "ip": "203.0.113.2", "others": [], "direct": True, "answer": None}
    live["Shop"] = object()
    desk.bridge._add(asked)
    desk.bridge.chooseProxy()

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
    wait(0.3)
    assert asked["answer"] is False and pages == ["Profiles"] and wanted == [] and not desk.settings
    live.clear()
    wait(0.3)
    assert wanted == ["Shop"]
