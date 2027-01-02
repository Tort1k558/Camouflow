import asyncio
import logging
import sys
import time

import pytest

from app.core import session_snapshot as snap
from app.core.browser_lifecycle import BrowserLifecycleManager

LOG = logging.getLogger("test")
FUTURE = time.time() + 86400


def cookie(name, **extra):
    return {"name": name, "value": name + "-value", "domain": "example.com", "path": "/", "expires": -1, **extra}


class Page:
    def __init__(self, context, url="about:blank"):
        self.context, self.url, self.handlers, self.fail = context, url, {}, False

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    async def goto(self, url, **_):
        if self.fail or url in self.context.unreachable:
            self.url = "chrome-error://chromewebdata/"
            raise RuntimeError("net")
        self.url = url

    async def bring_to_front(self):
        pass

    def close(self):
        self.context.pages.remove(self)
        for handler in self.handlers.get("close", []):
            handler(self)


class Context:
    def __init__(self, cookies=()):
        self.jar, self.handlers, self.unreachable, self.bad, self.gone = list(cookies), {}, set(), set(), False
        self.pages = []
        self.pages.append(Page(self))

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    async def cookies(self):
        if self.gone:
            raise RuntimeError("Target closed")
        return list(self.jar)

    async def add_cookies(self, cookies):
        if any(item["name"] in self.bad for item in cookies):
            raise ValueError("bad cookie")
        self.jar.extend(cookies)

    async def new_page(self):
        page = Page(self)
        self.pages.append(page)
        for handler in self.handlers.get("page", []):
            handler(page)
        return page


async def launch(directory, context, tabs=True):
    keeper = snap.SessionKeeper(directory, LOG, tabs)
    await keeper.restore_cookies(context)
    await keeper.start(context, context.pages[0])
    await asyncio.sleep(0.05)
    return keeper


def test_round_trip_and_nothing_readable_on_disk(tmp_path):
    snap.write_snapshot(tmp_path, ["https://a.example/x"], [cookie("sid")])
    assert snap.read_snapshot(tmp_path) == {"tabs": ["https://a.example/x"], "cookies": [cookie("sid")], "apply": ""}
    assert [p.name for p in tmp_path.iterdir()] == [snap.FILE_NAME]
    if sys.platform == "win32":
        assert b"sid-value" not in (tmp_path / snap.FILE_NAME).read_bytes()


@pytest.mark.parametrize("raw", [b"", b"junk", b"CFSESS1", b"CFSESS1Dnot-encrypted", b"CFSESS1P{", b'CFSESS1P{"schema":2}',
                                 b'CFSESS1P{"schema":1,"tabs":"x","cookies":[]}', b"CFSESS1P\xff\xfe"])
def test_damaged_snapshot_is_ignored(tmp_path, raw):
    (tmp_path / snap.FILE_NAME).write_bytes(raw)
    assert snap.read_snapshot(tmp_path) is None


def test_only_missing_unexpired_cookies_come_back():
    saved = [cookie("session"), cookie("kept", expires=FUTURE), cookie("expired", expires=5), cookie("newer", expires=FUTURE),
             cookie("noise", size=3), {"value": "nameless"}]
    result = snap.missing_cookies(saved, [cookie("newer", value="fresh")], time.time())
    assert [item["name"] for item in result] == ["session", "kept", "noise"]
    assert "size" not in result[-1]


def test_tabs_and_session_cookies_survive_a_restart(tmp_path):
    async def scenario():
        first = Context([cookie("sid")])
        keeper = await launch(tmp_path, first)
        await first.pages[0].goto("https://a.example/")
        await (await first.new_page()).goto("https://b.example/")
        await keeper.finish()
        second = Context()
        keeper = await launch(tmp_path, second)
        assert [page.url for page in second.pages] == ["https://a.example/", "https://b.example/"]
        assert [item["name"] for item in second.jar] == ["sid"]
        await keeper.finish()
    asyncio.run(scenario())


def test_automation_runs_get_cookies_but_neither_open_nor_forget_tabs(tmp_path):
    async def scenario():
        snap.write_snapshot(tmp_path, ["https://a.example/"], [cookie("sid")])
        context = Context()
        keeper = await launch(tmp_path, context, tabs=False)
        assert [page.url for page in context.pages] == ["about:blank"] and context.jar[0]["name"] == "sid"
        await context.pages[0].goto("https://scenario.example/")
        context.jar.append(cookie("new"))
        await keeper.finish()
        saved = snap.read_snapshot(tmp_path)
        assert saved["tabs"] == ["https://a.example/"] and [c["name"] for c in saved["cookies"]] == ["sid", "new"]
    asyncio.run(scenario())


def test_unreachable_tab_keeps_its_address_and_blank_window_keeps_previous_tabs(tmp_path):
    async def scenario():
        snap.write_snapshot(tmp_path, ["https://down.example/", "https://ok.example/"], [])
        context = Context()
        context.unreachable.add("https://down.example/")
        keeper = await launch(tmp_path, context)
        await keeper.save()
        assert snap.read_snapshot(tmp_path)["tabs"] == ["https://down.example/", "https://ok.example/"]
        context.pages.clear()
        await keeper.finish()
        assert snap.read_snapshot(tmp_path)["tabs"] == ["https://down.example/", "https://ok.example/"]
    asyncio.run(scenario())


def test_tabs_closing_one_by_one_are_kept_but_a_deliberate_close_is_recorded(tmp_path):
    async def scenario():
        context = Context()
        keeper = await launch(tmp_path, context)
        await context.pages[0].goto("https://a.example/")
        await (await context.new_page()).goto("https://b.example/")
        await keeper.save()
        context.pages[1].close()
        await keeper.save()
        assert snap.read_snapshot(tmp_path)["tabs"] == ["https://a.example/", "https://b.example/"]
        keeper._last_close -= snap.CLOSE_CONFIRM_SECONDS
        await keeper.finish()
        assert snap.read_snapshot(tmp_path)["tabs"] == ["https://a.example/"]
    asyncio.run(scenario())


def test_browser_that_disappeared_does_not_damage_the_last_snapshot(tmp_path):
    async def scenario():
        context = Context([cookie("sid")])
        keeper = await launch(tmp_path, context)
        await context.pages[0].goto("https://a.example/")
        assert await keeper.save()
        context.gone = True
        assert not await keeper.save()
        await keeper.finish()
        assert snap.read_snapshot(tmp_path)["tabs"] == ["https://a.example/"]
    asyncio.run(scenario())


def test_one_rejected_cookie_does_not_discard_the_others(tmp_path):
    async def scenario():
        snap.write_snapshot(tmp_path, [], [cookie("bad"), cookie("good")])
        context = Context()
        context.bad.add("bad")
        assert await snap.SessionKeeper(tmp_path, LOG, False).restore_cookies(context) == 1
        assert [item["name"] for item in context.jar] == ["good"]
    asyncio.run(scenario())


def test_storage_state_file_is_imported_once_until_it_changes(tmp_path):
    digest = snap.import_needed(tmp_path, lambda: b"one")
    assert digest
    snap.mark_imported(tmp_path, digest)
    assert snap.import_needed(tmp_path, lambda: b"one") is None
    assert snap.import_needed(tmp_path, lambda: b"two")


def test_browser_counts_as_closed_only_after_its_last_tab(tmp_path):
    async def scenario():
        context, closed = Context(), []
        manager = BrowserLifecycleManager("p", lambda: tmp_path, lambda: None, lambda: context, lambda: context.pages[0], LOG)
        manager.add_close_callback(lambda: closed.append(True))
        manager.attach_close_listeners()
        second = await context.new_page()
        context.pages[0].close()
        assert closed == []
        second.close()
        assert closed == [True]
    asyncio.run(scenario())


def test_memory_limit_warns_by_default_and_closes_before_killing_when_enforced(tmp_path, monkeypatch):
    manager = BrowserLifecycleManager("p", lambda: tmp_path, lambda: None, lambda: None, lambda: None, LOG)
    events = []
    monkeypatch.setattr(manager, "kill_profile_processes", lambda: events.append("kill"))
    manager.add_close_callback(lambda: events.append("close"))
    manager._memory_limit_enforced = False
    manager._handle_memory_limit(9999.0)
    assert events == []
    manager._memory_limit_enforced = True
    manager._handle_memory_limit(9999.0)
    manager._handle_memory_limit(9999.0)
    assert events == ["close"]
    manager._memory_stop_at = 0.0
    manager._handle_memory_limit(9999.0)
    assert events == ["close", "kill"]


def test_a_window_closed_by_its_cross_keeps_what_was_seen_last(tmp_path, monkeypatch):
    monkeypatch.setattr(snap, "LOOK_SECONDS", 0.01)

    async def scenario():
        context = Context([cookie("old", expires=FUTURE)])
        keeper = await launch(tmp_path, context)
        context.jar += [cookie("sid"), cookie("keep", expires=FUTURE)]  # signed in, no other page was opened
        await asyncio.sleep(0.05)
        context.jar = [cookie("old", expires=FUTURE), cookie("keep", expires=FUTURE), cookie("last", expires=FUTURE)]
        context.pages[0].close()  # the browser has forgotten the session cookie already
        await asyncio.sleep(0.05)
        context.gone = True
        await keeper.finish()
        assert {item["name"] for item in snap.read_snapshot(tmp_path)["cookies"]} == {"old", "keep", "sid", "last"}
    asyncio.run(scenario())


def test_signing_out_is_not_undone(tmp_path, monkeypatch):
    monkeypatch.setattr(snap, "LOOK_SECONDS", 0.01)

    async def scenario():
        context = Context([cookie("sid")])
        keeper = await launch(tmp_path, context)
        await asyncio.sleep(0.05)
        context.jar = [cookie("other")]
        await asyncio.sleep(0.05)
        context.jar = []
        context.pages[0].close()
        await asyncio.sleep(0.05)
        context.gone = True
        await keeper.finish()
        assert {item["name"] for item in snap.read_snapshot(tmp_path)["cookies"]} == {"other"}
    asyncio.run(scenario())
