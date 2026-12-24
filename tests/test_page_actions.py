"""A checkbox that was missed is tried again, and a failure is never reported as success."""
import asyncio

import pytest

from app.core import page_actions


class Box:
    def __init__(self, misses, now=False):
        self.misses, self.now, self.calls = misses, now, []

    async def set_checked(self, checked, **options):
        self.calls.append((checked, options))
        if self.misses:
            self.misses -= 1
        else:
            self.now = checked

    async def is_checked(self):
        return self.now


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def sleep(_):
        pass
    monkeypatch.setattr(page_actions.asyncio, "sleep", sleep)


@pytest.mark.parametrize("misses, wanted, before", [(0, True, False), (1, True, False), (2, False, True)])
def test_a_miss_is_repeated(misses, wanted, before):
    box = Box(misses, before)
    asyncio.run(page_actions.set_checked(box, wanted, timeout=5))
    assert box.now is wanted and box.calls == [(wanted, {"timeout": 5})] * (misses + 1)


def test_a_checkbox_that_cannot_be_changed_is_an_error():
    with pytest.raises(RuntimeError, match="did not change"):
        asyncio.run(page_actions.set_checked(Box(9), True))
