"""CloakBrowser gets a working search engine once per profile, on its own settings page."""
import asyncio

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
