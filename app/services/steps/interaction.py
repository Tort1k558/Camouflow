from typing import Dict

from app.core.page_actions import click, press, select_option, set_checked

from .base import StepResult


def _limit(step: Dict) -> Dict:
    """The time a person allowed for the step is for the action, too, not only for finding the element."""
    timeout = step.get("timeout_ms")
    return {"timeout": timeout} if isinstance(timeout, (int, float)) and not isinstance(timeout, bool) and timeout > 0 else {}


class InteractionSteps:
    async def _action_click(self, step: Dict) -> StepResult:
        element = await self._locate_element(step, wait=True)
        if element is None:
            return StepResult.stop("Element not found for click")
        options = _limit(step)
        if step.get("button"):
            options["button"] = step.get("button")
        if step.get("click_delay_ms") is not None:
            options["delay"] = step.get("click_delay_ms")
        await click(element, **options)
        return StepResult.next()

    async def _action_type(self, step: Dict) -> StepResult:
        required = step.get("required_variable")
        if required and not self.variables.get(str(required)):
            return StepResult.stop(f"Required profile variable is missing: {required}")
        lacking = self._lacking(step.get("value") or step.get("text"))
        if lacking:
            return StepResult.stop(lacking)
        element = await self._locate_element(step, wait=True)
        if element is None:
            return StepResult.stop("Element not found for typing")
        text = self._apply_template(step.get("value") or step.get("text") or "")
        clear = step.get("clear", True)
        try:
            await click(element, **_limit(step))
        except Exception:
            pass
        await self._human_type(element, text, clear=bool(clear))
        return StepResult.next()

    async def _action_select_option(self, step: Dict) -> StepResult:
        element = await self._locate_element(step, wait=True)
        if element is None:
            return StepResult.stop("Element not found for selection")
        lacking = self._lacking(step.get("value"))
        if lacking:
            return StepResult.stop(lacking)
        await select_option(element, self._apply_template(step.get("value", "")), **_limit(step))
        return StepResult.next()

    async def _action_set_checked(self, step: Dict) -> StepResult:
        value = str(step.get("value", "")).lower()
        if value not in {"true", "false"}:
            return StepResult.stop("Checkbox value must be true or false")
        element = await self._locate_element(step, wait=True)
        if element is None:
            return StepResult.stop("Checkbox not found")
        await set_checked(element, value == "true", **_limit(step))
        return StepResult.next()

    async def _action_press(self, step: Dict) -> StepResult:
        key = str(step.get("value", ""))
        if not key:
            return StepResult.stop("Key is required")
        element = await self._locate_element(step, wait=True)
        if element is None:
            return StepResult.stop("Element not found for key press")
        await press(element, key)
        return StepResult.next()
