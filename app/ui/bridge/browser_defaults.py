"""The settings of the page Browsers, each with values of its own."""
from typing import Any

from .browser_settings import BrowserSettingsBridge


class BrowserDefaultsBridge(BrowserSettingsBridge):
    def _set_active_value(self, key: str, value: Any) -> None:
        # Cores and the user agent lie inside another value, which was the one of the defaults themselves:
        # after "Reset defaults" they came back until the program was closed.
        data = self._active()
        for name in ("navigator_overrides", "window_overrides"):
            if isinstance(data.get(name), dict):
                data[name] = dict(data[name])
        super()._set_active_value(key, value)
