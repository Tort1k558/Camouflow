"""The End of a called scenario does not close the browser of the one that called it."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.services.steps.base import StepResult
from app.services.steps.flow import FlowSteps


def runner(steps, fail=False):
    done = []

    class Runner(FlowSteps):
        profile_name, logger, _scenario_stack = "P", logging.getLogger("test"), ["Main"]
        _scenario_library = {"Sub": SimpleNamespace(name="Sub", steps=steps)}

        def _apply_template(self, text):
            return text

        async def _execute_steps(self, steps, name, scenario_path=None):
            if fail:
                raise RuntimeError("lost")
            for step in steps:
                if (await getattr(self, "_action_" + step["action"])(step)).status == "end":
                    return True, None
            return True, None

        async def stop_run_capture(self):
            done.append("capture")

        async def close(self, force=False):
            done.append("closed")
    return Runner(), done


def test_the_browser_stays_after_a_called_scenario_and_closes_at_the_own_end():
    subject, done = runner([{"action": "end"}])
    assert asyncio.run(subject._action_run_scenario({"scenario": "Sub"})).status == StepResult.next().status and done == []
    assert asyncio.run(subject._action_end({})).status == "end" and done == ["capture", "closed"]


def test_a_failed_call_does_not_leave_it_nested():
    subject, done = runner([], fail=True)
    with pytest.raises(RuntimeError):
        asyncio.run(subject._action_run_scenario({"scenario": "Sub"}))
    asyncio.run(subject._action_end({}))
    assert done == ["capture", "closed"] and subject._scenario_stack == ["Main"]
