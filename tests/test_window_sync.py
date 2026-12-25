"""Synchronizing windows: what is passed on, to which tab, and what happens when something closes."""
import asyncio
import time
from types import SimpleNamespace

import pytest

from app.services import window_sync as module
from app.services.window_sync import Follower, WindowSync


class Page:
    def __init__(self, url="https://a.example/"):
        self.url, self.closed, self.log, self.main_frame, self.frames = url, False, [], None, []

    def is_closed(self):
        return self.closed

    async def close(self):
        self.closed = True

    async def goto(self, url, **_):
        self.url = url

    async def bring_to_front(self):
        self.log.append("front")

    def on(self, *_):
        pass


class Context:
    def __init__(self, *pages):
        self.pages = list(pages)

    def on(self, *_):
        pass

    remove_listener = on

    async def new_page(self):
        self.pages.append(Page("about:blank"))
        return self.pages[-1]


def follower(*pages):
    reports = []
    one = Follower("B", SimpleNamespace(context=Context(*pages), loop=None), lambda name, text: reports.append(text))
    return one, reports


def lead(*pages):
    sync = WindowSync(SimpleNamespace(context=Context(*pages), loop=None), {}, lambda *_: None)
    sent = []
    sync.active, sync._tabs, sync._listen = True, list(pages), lambda frame: None
    sync._send = lambda action, real=sync._send: sent.append(action) if sync._held is None else real(action)
    return sync, sent


def frame(page, url=None):
    page.url = url or page.url
    return SimpleNamespace(page=page, url=page.url, parent_frame=None)


def test_missing_tabs_are_opened_and_extra_ones_left_alone():
    async def work():
        few, _ = follower(Page())
        await few.start(["https://a.example/", "https://b.example/"])
        many, _ = follower(Page(), Page("https://own.example/"))
        await many.start(["https://a.example/"])
        new = Page("https://new.example/")
        many._opened(new)
        result = [page.url for page in few._tabs], [page.url for page in many._tabs]
        await few.stop()
        await many.stop()
        return result
    assert asyncio.run(work()) == (["https://a.example/", "https://b.example/"], ["https://a.example/", "https://new.example/"])


def test_after_a_closed_tab_numbers_still_match():
    async def work():
        pages = [Page(f"https://{n}.example/") for n in "abc"]
        one, _ = follower(*pages)
        one._tabs = list(pages)
        await one._apply({"kind": "close", "tab": 1})
        assert pages[1].closed and await one._tab(1) is pages[2]
        await one._apply({"kind": "close", "tab": 0})
        await one._apply({"kind": "close", "tab": 0})
        assert not pages[2].closed  # closing the last tab would close the browser
    asyncio.run(work())


def test_a_closed_tab_is_passed_on_but_a_closed_browser_is_not(monkeypatch):
    monkeypatch.setattr(module, "CLOSE_SECONDS", 0.01)

    async def work(close):
        pages = [Page(), Page(), Page()]
        sync, sent = lead(*pages)
        for number in close:
            sync._closed(pages[number])
        sync._send({"kind": "click", "tab": 0})
        await asyncio.sleep(0.05)
        return [(action["kind"], action["tab"]) for action in sent]
    assert asyncio.run(work([1])) == [("close", 1), ("click", 0)]
    assert asyncio.run(work([0, 1])) == [("close", 0), ("close", 0), ("click", 0)]
    assert asyncio.run(work([0, 1, 2])) == []


def test_only_the_first_page_after_an_action_belongs_to_it():
    page = Page()
    sync, sent = lead(page)
    sync._navigated(frame(page, "https://typed.example/"))
    sync._acted = time.monotonic()
    sync._navigated(frame(page, "https://clicked.example/"))
    sync._navigated(frame(page, "https://redirected.example/"))
    sync._loaded -= module.REDIRECT_SECONDS + 1
    sync._navigated(frame(page, "https://typed-again.example/"))
    sync._loaded -= module.REDIRECT_SECONDS + 1
    for address in ("file:///C:/secret.txt", "about:config", "https://user:pass@x.example/"):
        sync._navigated(frame(page, address))
    assert [action["value"] for action in sent] == ["https://typed.example/", "https://typed-again.example/"]


@pytest.mark.parametrize("item, words", [({"kind": "secret", "name": "Password"}, "Passwords"), ({"kind": "file", "name": "Photo"}, "files")])
def test_secrets_and_files_are_never_passed_on(item, words):
    sync, sent = lead(Page())
    notes = []
    sync._note = notes.append
    asyncio.run(sync._pass(None, item))
    assert sent == [] and words in notes[0]


def test_only_the_latest_text_of_a_field_is_typed(monkeypatch):
    monkeypatch.setattr(module.random, "uniform", lambda *_: 0)
    monkeypatch.setattr(module, "PAUSE_SECONDS", 0.05)
    done = []

    async def work():
        one, reports = follower(Page())

        async def apply(action):
            done.append((action["kind"], action["value"]))
            if action["value"] == "bad":
                raise LookupError
        one._apply = apply
        base = {"tab": 0, "frame": [], "name": "Name"}
        await one.start([])
        for kind, value, target in (("type", "a", "x"), ("type", "ab", "x"), ("type", "abc", "x"), ("type", "z", "y"), ("click", "bad", "z"), ("click", "", "z")):
            await one.add({"kind": kind, "value": value, "targets": [target], **base})
        await asyncio.sleep(0.4)
        await one.stop()
        return reports
    reports = asyncio.run(work())
    assert done == [("type", "abc"), ("type", "z"), ("click", "bad"), ("click", "")]
    assert reports == ["", "", "Not found on the page: Name", ""]
