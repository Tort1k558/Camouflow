"""Popups need a click and embedded sites have separate storage, as in ordinary browsers."""
from app.core import ordinary_defaults as defaults
from app.core.glint_launch import for_launch
from app.core.native.configuration import NativeConfiguration


def test_the_switches_are_those_of_the_installed_driver():
    """After an update of Playwright its list changes; then the constants in surface_driver.py need a look."""
    from pathlib import Path

    import playwright
    bundle = (Path(playwright.__file__).parent / "driver/package/lib/coreBundle.js").read_text(encoding="utf-8")
    assert "--disable-popup-blocking" in bundle
    assert all(name in bundle for name in defaults.ORIGINAL_DISABLED_FEATURES.split("=")[1].split(","))
    removed = set(defaults.ORIGINAL_DISABLED_FEATURES.split("=")[1].split(",")) - set(defaults.CHROMIUM_WITH.split("=")[1].split(","))
    assert removed == {"ThirdPartyStoragePartitioning"}


def test_glint():
    launch = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False)
    assert launch.context_options()["ignore_default_args"] == list(defaults.CHROMIUM_WITHOUT)
    assert [a for a in launch.launch_arguments() if a.startswith("--disable-features=")] == [defaults.CHROMIUM_WITH]


def test_cloakbrowser_list_is_extended_once():
    from cloakbrowser import browser
    defaults.ordinary_cloakbrowser()
    defaults.ordinary_cloakbrowser()
    assert all(browser.IGNORE_DEFAULT_ARGS.count(switch) == 1 for switch in defaults.CHROMIUM_WITHOUT) and "--enable-automation" in browser.IGNORE_DEFAULT_ARGS


def test_camoufox():
    from app.core.camoufox_options import LAUNCH_PREFS
    assert LAUNCH_PREFS["dom.disable_open_during_load"] is True and LAUNCH_PREFS["network.cookie.cookieBehavior"] == 5
