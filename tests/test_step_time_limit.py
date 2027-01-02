"""The time of a step limits the action, not only the search for its element."""
import asyncio

import pytest

from app.services.steps import interaction


@pytest.mark.parametrize("action, helper, step", [("_action_click", "click", {}), ("_action_type", "click", {"value": "a"}), ("_action_select_option", "select_option", {"value": "a"}), ("_action_set_checked", "set_checked", {"value": "true"})])
@pytest.mark.parametrize("limit, expected", [(1500, 1500), (None, None), (0, None), (True, None), ("soon", None)])
def test_the_limit_reaches_the_action(monkeypatch, action, helper, step, limit, expected):
    seen = []

    async def act(*_, **options):
        seen.append(options.get("timeout"))

    class Steps(interaction.InteractionSteps):
        variables = {}

        async def _locate_element(self, step, wait=False):
            return object()

        async def _human_type(self, *_, **__):
            pass

        def _lacking(self, value):
            return ""

        def _apply_template(self, value):
            return value
    monkeypatch.setattr(interaction, helper, act)
    asyncio.run(getattr(Steps(), action)({**step, "timeout_ms": limit}))
    assert seen == [expected]
