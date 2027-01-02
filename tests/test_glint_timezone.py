"""Without a proxy Glint tells the time of the place where the person really is."""
import asyncio
import logging
import time
from types import SimpleNamespace

import pytest

from app.core import glint_launch
from app.core.browser_interface import BrowserInterface


class Stop(Exception):
    pass


@pytest.mark.parametrize("found, settings, expected, asked", [
    (lambda: "Asia/Tokyo", {}, "Asia/Tokyo", 1), (lambda: None, {}, "Europe/Samara", 1), (lambda: time.sleep(0.5), {}, "Europe/Samara", 1),
    (lambda: "Asia/Tokyo", {"timezone": "Europe/Berlin"}, "Europe/Berlin", 0)])
def test_the_clock_fits_the_address(monkeypatch, tmp_path, found, settings, expected, asked):
    from app.core import browser_interface, glint_install
    from app.core.native import runtime
    calls, seen = [], []
    monkeypatch.setattr(glint_launch, "computer_timezone", lambda: "Europe/Samara")
    monkeypatch.setattr(glint_install, "resolve_executable", lambda _: tmp_path / "chrome.exe")
    monkeypatch.setattr(glint_install, "supports_whole_device", lambda _: False)
    monkeypatch.setattr(glint_install, "supports_chrome_name", lambda _: False)
    real = asyncio.wait_for
    monkeypatch.setattr(browser_interface.asyncio, "wait_for", lambda work, limit: real(work, 0.2 if limit == 6 else limit))

    class Runtime:
        has_resources = False

        def __init__(self, folder, executable, configuration):
            seen.append(configuration.timezone)

        async def start(self, **_):
            raise Stop
    monkeypatch.setattr(runtime, "NativeRuntime", Runtime)

    async def nothing(_):
        pass

    def detect():
        calls.append(1)
        return found()
    async def ready(_):
        pass

    fake = SimpleNamespace(person_present=True, bookmarks=[], _prepare_engine=ready, _native_runtime=None, _native_process_monitor=None, _browser_settings=settings, _proxy_config=None, profile_root=tmp_path, user_data_dir=tmp_path,
                           profile_name="P", logger=logging.getLogger("test"), _detect_browser_timezone=detect, _automation_arguments=lambda: (), _prepare_chromium_proxy=lambda: None,
                           _forget_unfinished_start=nothing)
    with pytest.raises(Stop):
        asyncio.run(BrowserInterface._start_native(fake))
    assert seen == [expected] and len(calls) == asked
