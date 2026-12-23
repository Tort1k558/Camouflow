"""How a real Glint profile is launched, on top of the reviewed engine configuration.

Verification runs use NativeConfiguration directly and keep its explicit environment. A profile a
person opens must instead match its proxy exit, use the real window and keep WebRTC inside the proxy.
"""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, fields
from pathlib import Path

from .native.configuration import NativeConfiguration

_EMULATED_GEOMETRY = ("viewport", "screen", "device_scale_factor", "is_mobile")
_GEOMETRY_NOTES = ("Document width differs", "Document height differs", "Document dpr differs",
                   "Document screen width differs", "Document screen height differs")

RENDERING_FILE = "glint-rendering.json"
# Hundredths. Windows computers differ here: the ClearType tuner and the display set both values.
_GAMMA = range(100, 221, 5)
_CONTRAST = range(0, 101, 5)


def text_rendering(profile_root: Path) -> tuple[int, int]:
    """Text gamma and contrast of one profile, chosen once.

    Canvas text then differs between profiles because it is drawn differently. Changing pixels
    after drawing would be visible to a page that reads back an image it has just written.
    """
    path = Path(profile_root) / RENDERING_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        gamma, contrast = data["text_gamma"], data["text_contrast"]
        if type(gamma) is int and type(contrast) is int and gamma in _GAMMA and contrast in _CONTRAST:
            return gamma, contrast
    except (OSError, ValueError, KeyError, TypeError):
        pass
    gamma, contrast = random.choice(_GAMMA), random.choice(_CONTRAST)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"schema": 1, "text_gamma": gamma, "text_contrast": contrast}), encoding="utf-8")
    os.replace(temporary, path)
    return gamma, contrast


def accept_languages(locale: str) -> str:
    """The language list desktop Chrome sends for a UI locale, e.g. pl-PL,pl,en-US,en."""
    values = [locale, locale.split("-")[0], "en-US", "en"]
    return ",".join(dict.fromkeys(values))


@dataclass(frozen=True)
class GlintLaunch(NativeConfiguration):
    proxied: bool = False
    real_window: bool = False
    text: tuple[int, int] | None = None

    def context_options(self, *, admission=None) -> dict:
        options = super().context_options(admission=admission)
        # Playwright would override the language in documents but not in workers, which sites can
        # compare. The command line sets it for the whole browser instead.
        del options["locale"]
        if self.real_window:
            # An emulated screen smaller than the browser window is impossible on a real computer.
            for key in _EMULATED_GEOMETRY:
                del options[key]
            options["no_viewport"] = True
        return options

    def launch_arguments(self, *, admission=None) -> list[str]:
        accept = "--accept-lang=" + self.locale
        arguments = ["--accept-lang=" + accept_languages(self.locale) if argument == accept else argument
                     for argument in super().launch_arguments(admission=admission)]
        arguments.append("--disable-blink-features=AutomationControlled")
        if self.proxied:
            # Without this, WebRTC reaches STUN servers directly and reveals the real address.
            arguments.append("--webrtc-ip-handling-policy=disable_non_proxied_udp")
        if self.real_window:
            arguments.append("--start-maximized")
        if self.text and self.privacy_policy.text_tuning == "native" and self.privacy_policy.font_rasterization == "native":
            arguments += [f"--text-gamma={self.text[0] / 100:g}", f"--text-contrast={self.text[1] / 100:g}"]
        return arguments

    def relevant_mismatches(self, mismatches: list[str]) -> list[str]:
        """Drop window-size differences when the real window was requested instead of an emulated one."""
        if not self.real_window:
            return mismatches
        return [note for note in mismatches if not any(text in note for text in _GEOMETRY_NOTES)]


def for_launch(configuration: NativeConfiguration, *, proxied: bool, headless: bool,
               proxy_locale: str = "", proxy_timezone: str = "", text: tuple[int, int] | None = None) -> GlintLaunch:
    """Match an unchanged default environment to the proxy exit and use the real window."""
    values = {field.name: getattr(configuration, field.name) for field in fields(NativeConfiguration)}
    if proxied and proxy_locale and configuration.locale == "en-US":
        values["locale"] = proxy_locale
    if proxied and proxy_timezone and configuration.timezone == "UTC":
        values["timezone"] = proxy_timezone
    real_window = (not headless and configuration.environment == "desktop" and configuration.device_scale_factor == 1
                   and (configuration.width, configuration.height) == (1366, 768))
    result = GlintLaunch(**values, proxied=proxied, real_window=real_window, text=text)
    result.validate()
    return result
