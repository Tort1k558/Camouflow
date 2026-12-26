"""Final browser options for Camoufox: keep the computer's own fonts when they are the right ones.

The wrapper always replaces the font list. Its replacement breaks light and semilight families,
which checkers report as masking, even when every listed font is really installed. A Windows
profile on Windows needs no replacement: the real fonts are the natural answer, and letter
spacing already differs between profiles. A Mac or Linux identity still needs the list, otherwise
a site would see the fonts of this computer's real system.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict
from app.core.ordinary_defaults import FIREFOX_PREFS

PREFIX = "CAMOU_CONFIG_"
CHUNK = 2047 if sys.platform == "win32" else 32767
# Firefox on Windows stops drawing a window that other windows cover completely. A click of a scenario waits
# for the next drawing, so it never ended in the lower of two profiles. Pages cannot read this preference.
KEEP_DRAWING = {"widget.windows.window_occlusion_tracking.enabled": False}
LAUNCH_PREFS = {**KEEP_DRAWING, **FIREFOX_PREFS}
_HOST_MARK = {"win32": "windows nt", "darwin": "macintosh", "linux": "linux"}


def host_os() -> str:
    """The wrapper's name for this computer's system."""
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def read_config(env: Dict[str, Any]) -> Dict[str, Any]:
    names = sorted((name for name in env if name.startswith(PREFIX)), key=lambda name: int(name[len(PREFIX):]))
    return json.loads("".join(str(env[name]) for name in names))


def write_config(env: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    text = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    result = {name: value for name, value in env.items() if not name.startswith(PREFIX)}
    result.update({f"{PREFIX}{index // CHUNK + 1}": text[index:index + CHUNK] for index in range(0, len(text), CHUNK)})
    return result


def with_own_fonts(options: Dict[str, Any]) -> Dict[str, Any]:
    """Drop the font list when the profile claims the system it really runs on."""
    config = read_config(options["env"])
    agent = str(config.get("navigator.userAgent") or "").lower()
    if "fonts" not in config or _HOST_MARK.get(sys.platform, "\0") not in agent:
        return options
    del config["fonts"]
    return {**options, "env": write_config(options["env"], config)}


def finalize(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Arguments for AsyncCamoufox. Fonts chosen by the user and virtual displays are left to the wrapper."""
    kwargs = {**kwargs, "firefox_user_prefs": {**LAUNCH_PREFS, **(kwargs.get("firefox_user_prefs") or {})}}
    if kwargs.get("fonts") or kwargs.get("headless") == "virtual":
        return kwargs
    from camoufox.utils import launch_options

    given = {key: value for key, value in kwargs.items() if key != "persistent_context"}
    hidden = given.get("headless") is True
    if hidden:
        # The wrapper fits the screen of a profile to the monitor only for visible windows. Without this a profile
        # had one screen when a person opened it and another when a scenario worked in it without a window.
        given["headless"] = False
    options = launch_options(**given)
    if hidden:
        options = {**options, "headless": True}
    return {"from_options": with_own_fonts(options), "persistent_context": bool(kwargs.get("persistent_context", False))}
