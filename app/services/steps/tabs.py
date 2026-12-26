import asyncio
from typing import Dict

from .base import StepResult

TAB_SECONDS = 10.0  # a click has ended, and the tab it opens is still on its way
LEAVING_SECONDS = 3.0


class TabSteps:
    """Tabs that a site opens and closes in its own time."""

    async def _tabs_until(self, ready, seconds: float) -> bool:
        end = asyncio.get_running_loop().time() + seconds
        while not ready(self.context.pages if self.context else []):
            if asyncio.get_running_loop().time() >= end:
                return False
            await asyncio.sleep(0.1)
        return True

    async def _action_switch_tab(self, step: Dict) -> StepResult:
        try:
            number = int(step.get("index") if step.get("index") is not None else step.get("tab_index"))
        except (TypeError, ValueError):
            number = 0  # chosen by a variable or left empty
        if number > 0:
            timeout = step.get("timeout_ms")
            await self._tabs_until(lambda pages: number < len(pages), float(timeout) / 1000 if timeout else TAB_SECONDS)
        return await super()._action_switch_tab(step)

    async def _action_close_tab(self, step: Dict) -> StepResult:
        """A recorded step knows how many tabs there were: a window that a site closes itself is not closed twice."""
        before = step.get("tabs_before")
        if isinstance(before, int) and await self._tabs_until(lambda pages: len(pages) < before, LEAVING_SECONDS):
            if self.context.pages:
                self.page = self.context.pages[0]
            return StepResult.next()
        return await super()._action_close_tab(step)
