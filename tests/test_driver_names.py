"""The names of the automation driver get other letters, and the driver always starts."""
import asyncio

import pytest
from playwright._impl import _transport
from playwright.async_api import async_playwright

from app.core import driver_names


def start():
    async def main():
        async with async_playwright() as driver:
            return driver.chromium.name
    return asyncio.run(main())


@pytest.mark.parametrize("folder", ["plain", "Папка с пробелом и буквами", "it's (1) & more"])
def test_the_driver_starts_from_any_folder(monkeypatch, tmp_path, folder):
    monkeypatch.setattr(driver_names, "DATA_ROOT", tmp_path / folder)
    monkeypatch.setattr(_transport, "get_driver_env", _transport.get_driver_env)
    monkeypatch.delenv("NODE_OPTIONS", raising=False)
    driver_names.hide_names()
    assert "driver-names.js" in _transport.get_driver_env()["NODE_OPTIONS"] and start() == "chromium"
    (tmp_path / folder / "engines/driver-names.js").unlink()  # removed by a cleaner: written again
    assert start() == "chromium" and (tmp_path / folder / "engines/driver-names.js").is_file()


def test_options_of_the_person_stay(monkeypatch, tmp_path):
    monkeypatch.setattr(driver_names, "DATA_ROOT", tmp_path)
    assert driver_names.with_other_names({"NODE_OPTIONS": "--no-warnings", "A": "1"})["NODE_OPTIONS"].startswith("--no-warnings --require ")


def test_a_folder_that_cannot_be_written_does_not_stop_the_driver(monkeypatch, tmp_path):
    (tmp_path / "engines").write_text("a file in the way", encoding="utf-8")
    monkeypatch.setattr(driver_names, "DATA_ROOT", tmp_path)
    assert driver_names.with_other_names({"A": "1"}) == {"A": "1"}


def test_the_names_are_still_in_the_driver():
    """After a new version of the driver the list has to be looked through again."""
    from pathlib import Path

    import playwright

    bundle = (Path(playwright.__file__).parent / "driver/package/lib/coreBundle.js").read_text(encoding="utf-8")
    assert all(name in bundle and name in driver_names.SCRIPT for name in ("UtilityScript", "InjectedScript", "__pwClock"))


def test_the_driver_still_starts_to_listen_in_the_places_we_know():
    """A page, a worker, a service worker: in each of them errors cost the page nothing more."""
    import re
    from pathlib import Path

    import playwright

    bundle = (Path(playwright.__file__).parent / "driver/package/lib/coreBundle.js").read_text(encoding="utf-8")
    asked = re.findall(r"^    \['(.+?)', `", driver_names.SCRIPT, re.M)
    assert len(asked) == 3 and all(text in bundle for text in asked) and "_sendMayFail(method" in bundle and "{ size: 0 }" in driver_names.SCRIPT
