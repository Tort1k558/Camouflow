import re
from typing import Optional

from app.services import two_factor

_CODE = re.compile(r"\{\{\s*" + two_factor.VARIABLE + r"\s*\}\}")


class TwoFactorSteps:
    """{{2fa_code}} in a step is the code of the moment when the step runs."""

    def _apply_template(self, raw: Optional[str]) -> Optional[str]:
        if raw is not None and two_factor.VARIABLE in str(raw) and two_factor.VARIABLE not in self.variables and _CODE.search(str(raw)):
            _, secret = two_factor.find(self.variables)
            if not secret:
                raise ValueError("This profile has no two-factor secret. Add it in the profile settings, tab Variables")
            raw = _CODE.sub(two_factor.code(secret)[0], str(raw))
        return super()._apply_template(raw)
