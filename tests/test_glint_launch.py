from dataclasses import replace

import pytest

from app.core.native.configuration import NativeConfiguration, accept_languages

WEBRTC = "--webrtc-ip-handling-policy=disable_non_proxied_udp"


def launch(configuration=NativeConfiguration(), **values):
    return configuration.for_launch(**{"proxied": True, "headless": False, "proxy_locale": "pl-PL", "proxy_timezone": "Europe/Warsaw", **values})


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
