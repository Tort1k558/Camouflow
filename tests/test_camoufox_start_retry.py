"""A Camoufox that starts without a window is started once more instead of waiting three minutes."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.core import browser_interface as module


class TimeoutError(Exception):  # noqa: A001 - the name is what the driver's error has
    pass


def start(monkeypatch, outcomes):
    limits, cleaned, prefs = [], [], []

    class Fox:
        def __init__(self, **options):
            limits.append(options["timeout"])
            prefs.append(options.get("firefox_user_prefs"))

        async def __aenter__(self):
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        async def __aexit__(self, *_):
            cleaned.append(True)
    monkeypatch.setattr(module, "_import_camoufox", lambda: Fox)
    monkeypatch.setattr("app.core.camoufox_options.finalize", lambda options: options)
    monkeypatch.setattr("app.core.camoufox_search.enable_installed", lambda: True)  # not the browser of this computer
    shrunk = []
    monkeypatch.setattr("app.core.ublock_cache.shrink", shrunk.append)

    async def ready(_):
        pass

    async def english(*_):
        return {}
    fake = SimpleNamespace(_prepare_engine=ready, _camoufox_language=english, _build_launch_kwargs=lambda: {"persistent_context": True}, logger=logging.getLogger("test"), profile_name="P", user_data_dir="profile")
    asyncio.run(module.BrowserInterface._start_camoufox(fake))
    assert [str(folder) for folder in shrunk] == ["profile"]
    assert prefs[0] is None and prefs[1:] == [module.WITHOUT_GRAPHICS_PROCESS] * (len(prefs) - 1)
    return fake.context, limits, len(cleaned)


def test_two_quick_starts_and_then_the_full_time(monkeypatch):
    context = SimpleNamespace(browser=None)
    assert start(monkeypatch, [context]) == (context, [40_000], 0)
    assert start(monkeypatch, [TimeoutError(), context]) == (context, [40_000, 45_000], 1)
    assert start(monkeypatch, [TimeoutError(), TimeoutError(), context]) == (context, [40_000, 45_000, 180_000], 2)


@pytest.mark.parametrize("outcomes, error", [([TimeoutError(), TimeoutError(), TimeoutError()], TimeoutError), ([ValueError()], ValueError)])
def test_other_errors_are_not_hidden(monkeypatch, outcomes, error):
    with pytest.raises(error):
        start(monkeypatch, outcomes)


def test_a_pressed_shift_does_not_stop_the_start(monkeypatch):
    """Firefox reads the variable from its environment, which it gets from this process."""
    monkeypatch.delenv("MOZ_DISABLE_SAFE_MODE_KEY", raising=False)
    start(monkeypatch, [SimpleNamespace(browser=None)])
    assert module.os.environ["MOZ_DISABLE_SAFE_MODE_KEY"] == "1"
