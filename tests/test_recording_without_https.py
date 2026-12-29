"""Chrome asks the person about a site without HTTPS: a recording waits for the answer, other errors still stop it."""
import asyncio
import threading
from types import SimpleNamespace

import pytest

from app.ui.bridge import recorder as module


def record(monkeypatch, message):
    stop, closed = threading.Event(), []

    async def nothing(*_, **__):
        return None

    async def goto(*_, **__):
        raise RuntimeError(message)

    async def close(**_):
        closed.append(True)
    page = SimpleNamespace(goto=goto, is_closed=lambda: False)
    monkeypatch.setattr(module, "BrowserInterface", lambda *_, **__: SimpleNamespace(start=nothing, close=close, page=page))
    monkeypatch.setitem(module.RECORDERS, "native", lambda: SimpleNamespace(attach=nothing, stop=nothing, speak=lambda words: None, active=True, snapshot=lambda: ([], [])))
    bridge = SimpleNamespace(_words={}, _stop=stop, _ready=False, _loop=None, _task=None, updated=SimpleNamespace(emit=lambda *_: None))

    async def run():
        task = asyncio.create_task(module.RecorderBridge._record(bridge, {"name": "p", "_browser_engine": "native"}, "http://shop.test/"))
        await asyncio.sleep(0.3)
        waiting = not task.done()
        stop.set()
        await task
        return waiting
    return lambda: asyncio.run(run()), bridge, closed


def test_the_question_of_the_browser_does_not_stop_a_recording(monkeypatch):
    run, bridge, closed = record(monkeypatch, "Page.goto: net::ERR_BLOCKED_BY_CLIENT at http://shop.test/")
    assert run() is True and bridge._ready and closed == [True]


def test_a_site_that_does_not_answer_does(monkeypatch):
    run, bridge, closed = record(monkeypatch, "Page.goto: net::ERR_CONNECTION_REFUSED at http://shop.test/")
    with pytest.raises(RuntimeError):
        run()
    assert not bridge._ready and closed == [True]
