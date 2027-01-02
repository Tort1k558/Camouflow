"""Popups need a click and embedded sites have separate storage, as in ordinary browsers."""
from app.core import ordinary_defaults as defaults
from app.core.glint_launch import for_launch
from app.core.native.configuration import NativeConfiguration


def test_the_switches_are_those_of_the_installed_driver():
    """After an update of Playwright its list changes; then the constants in surface_driver.py need a look."""
    from pathlib import Path

    import playwright
    bundle = (Path(playwright.__file__).parent / "driver/package/lib/coreBundle.js").read_text(encoding="utf-8")
    assert "--disable-popup-blocking" in bundle and "--hide-scrollbars" in bundle
    assert all(name in bundle for name in defaults.ORIGINAL_DISABLED_FEATURES.split("=")[1].split(","))
    removed = set(defaults.ORIGINAL_DISABLED_FEATURES.split("=")[1].split(",")) - set(defaults.CHROMIUM_WITH.split("=")[1].split(","))
    assert removed == {"ThirdPartyStoragePartitioning"}


def test_glint():
    launch = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False)
    assert launch.context_options()["ignore_default_args"] == list(defaults.CHROMIUM_WITHOUT)
    assert [a for a in launch.launch_arguments() if a.startswith("--disable-features=")] == [defaults.GLINT_WITH[0]]
    assert set(defaults.GLINT_WITH) <= set(launch.launch_arguments())


def test_cloakbrowser_list_is_extended_once():
    from cloakbrowser import browser
    defaults.ordinary_cloakbrowser()
    defaults.ordinary_cloakbrowser()
    assert all(browser.IGNORE_DEFAULT_ARGS.count(switch) == 1 for switch in defaults.CHROMIUM_WITHOUT) and "--enable-automation" in browser.IGNORE_DEFAULT_ARGS
    switches = browser.build_args(True, [], timezone=None, locale=None)
    assert "--no-sandbox" not in switches and "--no-sandbox" in browser.IGNORE_DEFAULT_ARGS and any(s.startswith("--fingerprint=") for s in switches)


def test_camoufox():
    from app.core.camoufox_options import LAUNCH_PREFS
    assert LAUNCH_PREFS["dom.disable_open_during_load"] is True and LAUNCH_PREFS["network.cookie.cookieBehavior"] == 5


def test_every_function_that_the_camoufox_package_calls_is_removed():
    """After an update of Camoufox new ones may appear; chrome_wide and firefox_wide compare whole pages."""
    import re
    from pathlib import Path

    import camoufox
    source = (Path(camoufox.__file__).parent / "fingerprints.py").read_text(encoding="utf-8")
    called = set(re.findall(r"\bw\.(set[A-Z]\w+)", source)) | set(re.findall(r"'(set[A-Z]\w+)', '\{val\}'", source))
    assert len(called) >= 12 and called <= set(defaults.CAMOUFOX_SETTERS)
    assert "wrappedJSObject" in defaults.CAMOUFOX_SCRIPT and not {"setTimeout", "setInterval"} & set(defaults.CAMOUFOX_SETTERS)


def test_cloakbrowser_has_the_storage_of_an_ordinary_profile(tmp_path, monkeypatch):
    import app.core.browser_interface as module
    from app.core.browser_interface import BrowserInterface
    monkeypatch.setattr(module, "checked_profile_dir_for_email", lambda _: tmp_path)

    def quota(**settings):
        browser = BrowserInterface("P", browser_engine="cloakbrowser", browser_settings=settings)
        return [a.split("=")[1] for a in browser._build_cloakbrowser_launch_kwargs()["args"] if a.startswith("--fingerprint-storage-quota=")]
    assert quota() == ["10240"] and quota(storage_quota=500) == ["500"] and quota(persistent_context=False) == []


def test_a_scenario_is_not_asked_about_sites_without_https():
    usual, alone = (set(switch.partition("=")[2].split(",")) for switch in (defaults.GLINT_WITH[0], defaults.GLINT_UNATTENDED))
    assert alone - usual == {"HttpsFirstBalancedMode", "HttpsFirstBalancedModeAutoEnable"} and usual - alone == {"HttpsUpgrades"}


def test_a_new_glint_profile_does_not_try_to_sign_in_to_windows():
    for switch in (defaults.GLINT_WITH[0], defaults.GLINT_UNATTENDED):
        assert {"AutofillAiWalletPrivatePasses", "AutofillAmbientAutofill"} <= set(switch.partition("=")[2].split(","))


def test_only_a_profile_of_a_person_tells_the_truth_about_hidden_tabs():
    assert defaults.GLINT_ATTENDED == "--glint-natural-focus"
    assert defaults.GLINT_ATTENDED not in defaults.GLINT_UNATTENDED and defaults.GLINT_ATTENDED not in defaults.GLINT_WITH


def test_hidden_tabs_of_a_person_are_slow_and_a_flood_of_calls_is_stopped():
    from dataclasses import replace

    launch = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False)
    person = replace(launch, extra_arguments=(defaults.GLINT_ATTENDED,)).context_options()["ignore_default_args"]
    scenario = launch.context_options()["ignore_default_args"]
    assert "--disable-ipc-flooding-protection" in scenario and set(person) - set(scenario) == set(defaults.GLINT_ATTENDED_WITHOUT)
