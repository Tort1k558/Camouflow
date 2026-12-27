"""A page that hangs ends its step; long steps are left alone."""
import asyncio
import time

import pytest

from app.services.steps import guard


@pytest.mark.parametrize("step, seconds", [
    ({"action": "goto", "timeout_ms": 45000}, 45 * 2 + 8 + 90), ({"action": "goto", "timeout_ms": 45000, "retry_count": 0}, 45 + 8 + 90), ({"action": "click"}, 120),
    ({"action": "wait_element", "timeout_ms": 0}, None), ({"action": "sleep", "seconds": 9999}, None), ({"action": "python"}, None), ({"action": "run_scenario"}, None),
    ({"action": "http_request"}, None), ({"action": "click", "timeout_ms": "soon"}, 120)])
def test_limits(step, seconds):
    assert guard.seconds_allowed(step) == seconds


def test_long_text_gets_more_time():
    assert guard.seconds_allowed({"action": "type"}, "x" * 500) == 620


def test_an_answer_and_an_error_pass_through():
    async def answer():
        return 5

    async def trouble():
        raise ValueError("x")
    assert asyncio.run(guard.watch(answer(), 1)) == 5
    with pytest.raises(ValueError):
        asyncio.run(guard.watch(trouble(), 1))


def test_a_hang_ends_and_its_work_is_canceled():
    seen = []

    async def hang():
        try:
            await asyncio.sleep(60)
        finally:
            seen.append("canceled")
    began = time.monotonic()
    with pytest.raises(guard.Stuck, match="stopped responding"):
        asyncio.run(guard.watch(hang(), 0.3))
    assert time.monotonic() - began < 3 and seen == ["canceled"]


def test_cancel_does_not_wait_for_the_page_and_a_file_may_take_longer(monkeypatch):
    monkeypatch.setattr(guard, "AFTER_CANCEL", 0.3)
    with pytest.raises(guard.Stuck, match="Canceled"):
        asyncio.run(guard.watch(asyncio.sleep(60), None, lambda: True))

    async def file():
        await asyncio.sleep(0.9)
        return "came"
    until = time.monotonic() + 5
    assert asyncio.run(guard.watch(file(), 0.1, allowed_until=lambda: until)) == "came"
