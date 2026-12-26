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
    monkeypatch.setattr(module.db, "checked_profile_storage", lambda name, scope: tmp_path / name)
    H.write(tmp_path / "Fox", "open", exit=HERE)
    H.write(tmp_path / "Far", "open", exit="PL \u00b7 203.0.113.9")
    H.write(tmp_path / "Shop", "open", exit=HERE)
    profiles = SimpleNamespace(_accounts_cache=[{"name": name} for name in ("Shop", "Fox", "Far")], _live_browsers={}, _render_accounts=lambda: None)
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
    assert not opened and shared == "Fox" and asked == [{"name": "Shop", "exit": HERE, "others": [{"name": "Fox", "when": "less than an hour ago"}]}]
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
    assert [ago(value) for value in (60, 7200, 47 * 3600, 5 * 86400)] == ["less than an hour ago", "2 h ago", "47 h ago", "5 days ago"]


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
