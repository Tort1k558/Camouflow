"""Settings of a profile that came from somebody else: an archive or a team. None of them may start a program or name a file here."""
from __future__ import annotations

from typing import Any, Dict, List

# Which program is started, whose extensions are loaded, which file is read. A person chooses these on the page Browsers, for all profiles.
_OF_THIS_COMPUTER = ("executable_path", "binary_source", "binary_store", "addons", "extension_paths", "storage_state_path")
# Chromium has hundreds of arguments, and some start any program instead of a part of the browser: only known harmless ones stay.
_HARMLESS = frozenset({
    "--window-size", "--window-position", "--start-maximized", "--start-fullscreen", "--lang", "--accept-lang", "--force-device-scale-factor",
    "--force-color-profile", "--force-dark-mode", "--disable-gpu", "--mute-audio", "--hide-scrollbars", "--disable-http2", "--disable-quic"})


def _harmless(argument: str) -> bool:
    name = argument.partition("=")[0]
    return name in _HARMLESS or name.startswith("--fingerprint-")


def clean(settings: Any) -> Dict[str, Any]:
    if not isinstance(settings, dict):
        return {}
    kept = {key: value for key, value in settings.items() if key not in _OF_THIS_COMPUTER}
    if "launch_args" in kept:
        raw = kept["launch_args"]
        given: List[Any] = raw.replace("\r", "\n").replace(",", "\n").split("\n") if isinstance(raw, str) else raw if isinstance(raw, list) else []
        kept["launch_args"] = [str(item).strip() for item in given if _harmless(str(item).strip())]
    return kept
