"""Take back switches of the automation driver that make a browser differ from an ordinary one.

The driver lets every page open windows without a click and lets a site embedded in another one see the
storage it has as a site of its own. Ordinary Chrome and Firefox do neither, and a page can test both.
It also hides scroll bars when a browser works without a window.
"""

from __future__ import annotations

import functools
import json

from .native.surface_driver import ORIGINAL_DISABLED_FEATURES, PARTITIONED_DISABLED_FEATURES

# Chrome stops a flood of calls such as history.replaceState after 200; without the limit all 300 of a test go through.
CHROMIUM_WITHOUT = ("--disable-popup-blocking", "--hide-scrollbars", "--disable-ipc-flooding-protection", ORIGINAL_DISABLED_FEATURES)
CHROMIUM_WITH = PARTITIONED_DISABLED_FEATURES
# With either of these a new profile tries to sign in to Windows with an empty password, and ten such tries lock the
# account of the person for ten minutes (issues.chromium.org/541310282). Only both together help. Pages see no difference.
_NO_WINDOWS_SIGN_IN = ",AutofillAiWalletPrivatePasses,AutofillAmbientAutofill"
# Removes the bar "You are using an unsupported command-line flag" above every page: it worried people,
# and a page could measure that it is lower than in Chrome. On Windows the switch does nothing to pages.
GLINT_WITH = (CHROMIUM_WITH + _NO_WINDOWS_SIGN_IN, "--test-type")
# Chrome 159 asks in a window of its own before it opens a site without HTTPS. A person answers it; a scenario cannot,
# because the window is not a part of the page. HTTPS is still tried first, otherwise http://shop.com in a scenario would
# come without the secure cookies of the shop. The last of two equal switches counts.
# The driver makes every page say that it is visible and focused, all tabs at once and a minimized window too. Nobody's
# browser does that. Scenarios need it to work in the background; a profile opened by a person does not. Glint 1.5.
GLINT_ATTENDED = "--glint-natural-focus"
# And a hidden tab has slow timers, as in Chrome: once a second. Covered windows stay awake for the window sync.
GLINT_ATTENDED_WITHOUT = ("--disable-background-timer-throttling", "--disable-renderer-backgrounding")
GLINT_UNATTENDED = GLINT_WITH[0].replace("HttpsUpgrades,", "") + ",HttpsFirstBalancedMode,HttpsFirstBalancedModeAutoEnable"
FIREFOX_PREFS = {
    "dom.disable_open_during_load": True, "network.cookie.cookieBehavior": 5,
    "dom.webserial.enabled": True,  # present in Firefox 152
    # Camoufox cannot load Widevine, and a page that asked for it waited forever instead of getting "no".
    "media.gmp-widevinecdm.enabled": False, "media.gmp-widevinecdm.visible": False,
}
# Camoufox puts functions of its own into every page and expects a script to call them once, after which they
# disappear. Profiles get their values in another way, so nobody called them, and one line was enough for a site
# to recognize the browser. The page itself is reached through wrappedJSObject: init scripts live in another world.
CAMOUFOX_SETTERS = (
    "setAudioFingerprintSeed", "setCanvasSeed", "setFontList", "setFontSpacingSeed", "setNavigatorHardwareConcurrency", "setNavigatorOscpu",
    "setNavigatorPlatform", "setNavigatorUserAgent", "setScreenColorDepth", "setScreenDimensions", "setSpeechVoices", "setTimezone",
    "setWebGLRenderer", "setWebGLVendor", "setWebRTCIPv4", "setWebRTCIPv6",
)
CAMOUFOX_SCRIPT = "{ const page = window.wrappedJSObject || window; for (const name of " + json.dumps(CAMOUFOX_SETTERS) + ") delete page[name]; }"
_NO_SANDBOX = "--no-sandbox"


def ordinary_cloakbrowser() -> None:
    """CloakBrowser has no options for it, only its own lists of switches.

    Both it and the driver turn the sandbox off, which protects the computer from a malicious page.
    """
    from cloakbrowser import browser

    ignored = getattr(browser, "IGNORE_DEFAULT_ARGS", None)
    if isinstance(ignored, list):
        ignored.extend(switch for switch in (*CHROMIUM_WITHOUT, _NO_SANDBOX) if switch not in ignored)
    original = getattr(browser, "get_default_stealth_args", None)
    if callable(original) and not getattr(original, "with_sandbox", False):
        @functools.wraps(original)
        def with_sandbox() -> list:
            return [argument for argument in original() if argument != _NO_SANDBOX]

        with_sandbox.with_sandbox = True
        browser.get_default_stealth_args = with_sandbox
