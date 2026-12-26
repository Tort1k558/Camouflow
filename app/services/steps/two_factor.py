import asyncio
import re
from typing import Dict, Optional

from app.services import two_factor

ENDING = 5  # seconds that typing and pressing a button may take
_CODE = re.compile(r"\{\{\s*" + two_factor.VARIABLE + r"\s*\}\}")


class TwoFactorSteps:
    """{{2fa_code}} in a step is the code of the moment when the step runs."""

    async def _action_type(self, step: Dict):
        """A code that ends while it is being typed is refused, so the next one is awaited."""
        if _CODE.search(str(step.get("value") or step.get("text") or "")) and two_factor.VARIABLE not in self.variables:
            _, secret = two_factor.find(self.variables)
            left = two_factor.code(secret)[1] if secret else 30
            if left <= ENDING:
                await asyncio.sleep(left + 0.5)
        return await super()._action_type(step)

    def _apply_template(self, raw: Optional[str]) -> Optional[str]:
        if raw is not None and two_factor.VARIABLE in str(raw) and two_factor.VARIABLE not in self.variables and _CODE.search(str(raw)):
            _, secret = two_factor.find(self.variables)
            if not secret:
                raise ValueError("This profile has no two-factor secret. Add it in the profile settings, tab Variables")
            raw = _CODE.sub(two_factor.code(secret)[0], str(raw))
        return super()._apply_template(raw)
