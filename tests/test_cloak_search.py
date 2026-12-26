"""CloakBrowser gets a working search engine once per profile, on its own settings page."""
import asyncio
import json

import pytest

from app.core import cloak_search


class Context:
    def __init__(self, result="set"):
        self.result, self.log = result, []

    async def new_page(self):
        self.log.append("open")
        return self

    async def goto(self, address, **_):
        self.log.append(address)

    async def evaluate(self, _):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    async def close(self):
        self.log.append("close")


@pytest.mark.parametrize("result", ["set", "kept"])
def test_it_is_done_once(tmp_path, result):
    context = Context(result)
    assert asyncio.run(cloak_search.choose(context, tmp_path)) and context.log == ["open", "chrome://settings/search", "close"]
    assert asyncio.run(cloak_search.choose(context, tmp_path)) and len(context.log) == 3


@pytest.mark.parametrize("result", ["failed", RuntimeError("crash")])
def test_a_failure_is_tried_again_next_time_and_stops_nothing(tmp_path, result):
    context = Context(result)
    assert not asyncio.run(cloak_search.choose(context, tmp_path)) and context.log[-1] == "close" and not list(tmp_path.iterdir())


@pytest.mark.parametrize("before, changed", [(None, True), ({}, True), ({"profile": {"name": "Имя"}}, True), ({"credentials_enable_service": False}, False)])
def test_passwords_are_offered_unless_the_person_said_no(tmp_path, before, changed):
    path = tmp_path / "Default" / "Preferences"
    if before is not None:
        path.parent.mkdir()
        path.write_text(json.dumps(before), encoding="utf-8")
    assert cloak_search.offer_passwords(tmp_path) is changed and not cloak_search.offer_passwords(tmp_path)
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after == {**(before or {}), "credentials_enable_service": changed} and len(list(path.parent.iterdir())) == 1


@pytest.mark.parametrize("broken", ["{", "[]"])
def test_a_broken_settings_file_is_left_to_the_browser(tmp_path, broken):
    path = tmp_path / "Default" / "Preferences"
    path.parent.mkdir()
    path.write_text(broken, encoding="utf-8")
    assert not cloak_search.offer_passwords(tmp_path) and path.read_text(encoding="utf-8") == broken and len(list(path.parent.iterdir())) == 1
