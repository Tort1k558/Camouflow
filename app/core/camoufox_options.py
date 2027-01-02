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
from pathlib import Path
from typing import Any, Dict, List
from app.core.camoufox_own_fonts import without_foreign_fonts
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


def computer_language() -> str:
    """The language of this computer, such as "ru"; empty when it is not known."""
    try:
        from PyQt6.QtCore import QLocale

        return QLocale.system().name().partition("_")[0].lower()
    except ImportError:
        return ""


def voices_of(locale: str) -> List[Dict[str, Any]]:
    """What Windows in this language has: its own voices and one English, written as Firefox writes them."""
    from camoufox.fingerprints import _generate_random_voice_subset

    known = _generate_random_voice_subset("windows", locale)  # Anna in it is of Windows 7
    own = sorted((str(voice["name"]) for voice in known if str(voice["lang"]).lower() == locale.lower()
                  and " Anna " not in str(voice["name"])), key=lambda name: " Desktop" in name)
    pairs = [(name, locale) for name in own]
    english = ("Microsoft Zira Desktop - English (United States)", "en-US")
    if english not in pairs:
        pairs.append(english)
    return [{"name": name, "lang": lang, "voiceUri": f"urn:moz-tts:sapi:{name}?{lang}", "isDefault": False, "isLocalService": True} for name, lang in pairs]


def with_own_fonts(options: Dict[str, Any]) -> Dict[str, Any]:
    """Drop the lists of fonts and voices when the profile claims the system it really runs on.

    The invented voices were fifty for every profile, with addresses unlike those of Windows, and speaking with any
    of them failed. Without the list a page sees the few voices of the computer, and they speak. A profile in another
    language must not show them: Russian voices in a German browser tell where the person is.
    """
    config = read_config(options["env"])
    agent = str(config.get("navigator.userAgent") or "").lower()
    if "fonts" not in config or _HOST_MARK.get(sys.platform, "\0") not in agent:
        return options
    for name in ("fonts", "voices", "voices:blockIfNotDefined"):
        config.pop(name, None)
    language, region = str(config.get("locale:language") or ""), str(config.get("locale:region") or "")
    if sys.platform == "win32" and language and language.lower() != computer_language():
        config["voices"] = voices_of(f"{language}-{region}" if region else language)
        config["voices:blockIfNotDefined"] = True
    options = {**options, "env": write_config(options["env"], config)}
    clean = without_foreign_fonts(str(options["executable_path"])) if options.get("executable_path") else None
    return {**options, "executable_path": clean} if clean else options


# Firefox writes what it is started with into the profile. The wrapper names these only when they are on,
# so a switch that a person had turned off stayed on in that profile for ever.
SWITCHES = {
    "block_images": "permissions.default.image", "block_webrtc": "media.peerconnection.enabled",
    "block_webgl": "webgl.disabled", "disable_coop": "browser.tabs.remote.useCrossOriginOpenerPolicy",
}


def forget_switches(folder: Path, kwargs: Dict[str, Any]) -> bool:
    """Before a start: takes the switches that are off now out of the profile. Whether there were any."""
    lines = tuple(f'user_pref("{name}",' for switch, name in SWITCHES.items() if not kwargs.get(switch))
    found = False
    for file in (folder / "prefs.js", folder / "user.js"):
        try:
            old = file.read_bytes()
            kept = b"".join(line for line in old.splitlines(True) if not line.decode("utf-8", "replace").startswith(lines))
            if kept != old:
                fresh = file.with_name(file.name + ".camouflow")
                fresh.write_bytes(kept)
                fresh.replace(file)
                found = True
        except FileNotFoundError:
            continue
    return found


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
