"""Take back two switches of the automation driver that make a browser differ from an ordinary one.

The driver lets every page open windows without a click and lets a site embedded in another one see the
storage it has as a site of its own. Ordinary Chrome and Firefox do neither, and a page can test both.
"""

from __future__ import annotations

from .native.surface_driver import ORIGINAL_DISABLED_FEATURES, PARTITIONED_DISABLED_FEATURES

CHROMIUM_WITHOUT = ("--disable-popup-blocking", ORIGINAL_DISABLED_FEATURES)
CHROMIUM_WITH = PARTITIONED_DISABLED_FEATURES
FIREFOX_PREFS = {"dom.disable_open_during_load": True, "network.cookie.cookieBehavior": 5}


def ordinary_cloakbrowser() -> None:
    """CloakBrowser has no option for it, only its own list of driver switches to leave out."""
    from cloakbrowser import browser

    ignored = getattr(browser, "IGNORE_DEFAULT_ARGS", None)
    if isinstance(ignored, list):
        ignored.extend(switch for switch in CHROMIUM_WITHOUT if switch not in ignored)
