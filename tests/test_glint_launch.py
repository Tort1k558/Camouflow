from dataclasses import replace

import pytest

from app.core.glint_launch import accept_languages, for_launch
from app.core.native.configuration import NativeConfiguration

WEBRTC = "--webrtc-ip-handling-policy=disable_non_proxied_udp"


def launch(configuration=NativeConfiguration(), **values):
    return for_launch(configuration, **{"proxied": True, "headless": False, "proxy_locale": "pl-PL", "proxy_timezone": "Europe/Warsaw", **values})


def test_proxy_launch_matches_the_exit_country_and_blocks_direct_webrtc():
    result = launch()
    assert (result.locale, result.timezone) == ("pl-PL", "Europe/Warsaw")
    assert WEBRTC in result.launch_arguments()
    assert "--accept-lang=pl-PL,pl,en-US,en" in result.launch_arguments()


def test_direct_launch_keeps_webrtc_and_configured_environment():
    result = launch(proxied=False)
    assert (result.locale, result.timezone) == ("en-US", "UTC") and WEBRTC not in result.launch_arguments()


def test_explicit_profile_values_win_over_the_proxy():
    result = launch(NativeConfiguration(locale="de-DE", timezone="Europe/Berlin"))
    assert (result.locale, result.timezone) == ("de-DE", "Europe/Berlin")


@pytest.mark.parametrize("change", [{"environment": "mobile_web"}, {"device_scale_factor": 2.0}, {"width": 1280, "height": 720}])
def test_requested_viewports_are_still_emulated(change):
    options = launch(replace(NativeConfiguration(), **change)).context_options()
    assert "viewport" in options and "no_viewport" not in options


def test_default_desktop_profile_uses_the_real_window_only_when_visible():
    options = launch().context_options()
    assert options["no_viewport"] is True and not {"viewport", "screen", "device_scale_factor", "is_mobile"} & set(options)
    assert "viewport" in launch(headless=True).context_options()


def test_verification_configuration_is_unchanged():
    assert NativeConfiguration().launch_arguments() == ["--lang=en-US", "--accept-lang=en-US"]
    assert "viewport" in NativeConfiguration().context_options()


@pytest.mark.parametrize("locale,expected", [("en-US", "en-US,en"), ("en-GB", "en-GB,en,en-US"), ("pl-PL", "pl-PL,pl,en-US,en"), ("de", "de,en-US,en")])
def test_language_list(locale, expected):
    assert accept_languages(locale) == expected


def test_health_check_ignores_window_size_only_for_the_real_window():
    notes = ["Document width differs from configured 1366", "Document screen height differs from configured 768",
             "Document timezone differs from configured identifier; check IANA aliases"]
    assert launch().relevant_mismatches(notes) == notes[2:]
    assert launch(headless=True).relevant_mismatches(notes) == notes


def test_every_engine_setting_is_carried_into_the_launch():
    configuration = NativeConfiguration(locale="de-DE", color_scheme="dark", contrast="more", permissions=("geolocation",))
    result = launch(configuration)
    assert (result.color_scheme, result.contrast, result.permissions) == ("dark", "more", ("geolocation",))
    assert result.privacy_policy is configuration.privacy_policy


def test_language_is_set_for_the_whole_browser_not_only_for_documents():
    for headless in (False, True):
        result = launch(headless=headless)
        assert "locale" not in result.context_options()
        assert {"--lang=pl-PL", "--accept-lang=pl-PL,pl,en-US,en"} <= set(result.launch_arguments())


def test_text_rendering_is_chosen_once_and_differs_between_profiles(tmp_path):
    from app.core.glint_launch import RENDERING_FILE, text_rendering

    chosen = []
    for index in range(30):
        root = tmp_path / str(index)
        root.mkdir()
        first = text_rendering(root)
        assert text_rendering(root) == first
        assert [path.name for path in root.iterdir()] == [RENDERING_FILE]
        chosen.append(first)
    assert len(set(chosen)) > 15


@pytest.mark.parametrize("content", ["", "{", "[]", '{"text_gamma": 180}', '{"text_gamma": 900, "text_contrast": 5}', '{"text_gamma": true, "text_contrast": 5}'])
def test_damaged_text_rendering_is_replaced_once(tmp_path, content):
    from app.core.glint_launch import RENDERING_FILE, text_rendering

    (tmp_path / RENDERING_FILE).write_text(content, encoding="utf-8")
    repaired = text_rendering(tmp_path)
    assert text_rendering(tmp_path) == repaired


def test_text_rendering_arguments_yield_to_an_explicit_policy():
    from app.core.native.privacy import NativePrivacyPolicy

    assert {"--text-gamma=1.85", "--text-contrast=0.4"} <= set(launch(text=(185, 40)).launch_arguments())
    assert not any(argument.startswith("--text-") for argument in launch().launch_arguments())
    chosen = replace(launch(text=(185, 40)), privacy_policy=NativePrivacyPolicy(text_tuning="gamma-1400"))
    object.__setattr__(chosen.privacy_policy, "require_verified_runtime", lambda admission=None: None)
    assert [argument for argument in chosen.launch_arguments() if argument.startswith("--text-")] == ["--text-gamma=1.4"]
