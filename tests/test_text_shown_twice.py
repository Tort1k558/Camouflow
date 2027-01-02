"""Shops repeat the price in a header that sticks to the top; each profile has its own scale, so only some of them see two."""
import asyncio

import pytest

from app.services.steps.data import *  # noqa: F401,F403
from app.services.steps.helpers import *  # noqa: F401,F403
from app.services.steps import data, helpers


def _class(module, method):
    return next(value for value in vars(module).values() if isinstance(value, type) and method in vars(value))


class Locator:
    def __init__(self, texts):
        self.texts, self.first = texts, self
        self.read = 0

    async def all_inner_texts(self):
        return self.texts

    async def wait_for(self, **_):
        if len(self.texts) > 1:
            raise RuntimeError(f"Locator.wait_for: Error: strict mode violation: resolved to {len(self.texts)} elements")


class Steps(_class(data, "_action_extract"), _class(helpers, "_shown_twice")):
    def __init__(self, texts):
        self.locator = Locator(texts)

    async def _resolve_frame(self, step):
        return None

    def _build_locator(self, frame, step):
        return self.locator

    def _selector_state(self, step):
        return "visible"


@pytest.mark.parametrize("texts, found", [(["62 999\u00a0₽", "62 999 ₽"], True), (["62 999 ₽", "60 000 ₽"], False), (["", ""], False), (["62 999 ₽"], False)])
def test_only_the_same_text_everywhere_is_taken(texts, found):
    steps = Steps(texts)
    assert (asyncio.run(steps._shown_twice({})) is steps.locator) is found


@pytest.mark.parametrize("step", [{}, {"attribute": "href"}, {"format": "table"}])
def test_different_places_still_stop_the_task(step):
    texts = ["1 ₽", "2 ₽"] if not step else ["1 ₽", "1 ₽"]
    with pytest.raises(RuntimeError, match="strict mode"):
        asyncio.run(Steps(texts)._action_extract({"selector": ".price", **step}))
