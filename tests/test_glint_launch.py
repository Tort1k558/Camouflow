from dataclasses import replace

import pytest

from app.core.glint_launch import DEVICE_FILE, GlintDevice, accept_languages, for_launch, host_screen, profile_device, set_aside_unfinished
from app.core.native.privacy import NativePrivacyPolicy
from app.core.native.configuration import NativeConfiguration

WEBRTC = "--webrtc-ip-handling-policy=disable_non_proxied_udp"


def launch(configuration=NativeConfiguration(), **values):
    return for_launch(configuration, **{"proxied": True, "headless": False, "proxy_locale": "pl-PL", "local_timezone": "Europe/Warsaw", **values})


def test_proxy_launch_matches_the_exit_country_and_blocks_direct_webrtc():
    result = launch()
    assert (result.locale, result.timezone) == ("pl-PL", "Europe/Warsaw")
    assert WEBRTC in result.launch_arguments()
    assert "--accept-lang=pl-PL,pl,en-US,en" in result.launch_arguments()


def test_direct_launch_keeps_webrtc_and_language_but_not_the_clock_of_london():
    result = launch(proxied=False)
    assert (result.locale, result.timezone) == ("en-US", "Europe/Warsaw") and launch(proxied=False, local_timezone="").timezone == "UTC" and WEBRTC not in result.launch_arguments()


def test_explicit_profile_values_win_over_the_proxy():
    result = launch(NativeConfiguration(locale="de-DE", timezone="Europe/Berlin"))
    assert (result.locale, result.timezone) == ("de-DE", "Europe/Berlin")


@pytest.mark.parametrize("change", [{"environment": "mobile_web"}, {"device_scale_factor": 2.0}, {"width": 1280, "height": 720}])
def test_requested_viewports_are_still_emulated(change):
    options = launch(replace(NativeConfiguration(), **change)).context_options()
    assert "viewport" in options and "no_viewport" not in options


def test_default_desktop_profile_uses_a_real_window():
    options = launch().context_options()
    assert options["no_viewport"] is True and not {"viewport", "screen", "device_scale_factor", "is_mobile"} & set(options)
    assert launch(headless=True).context_options() == options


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
    assert launch(NativeConfiguration(width=1280, height=720)).relevant_mismatches(notes) == notes


def test_every_engine_setting_is_carried_into_the_launch():
    configuration = NativeConfiguration(locale="de-DE", color_scheme="dark", contrast="more", permissions=("geolocation",))
    result = launch(configuration)
    assert (result.color_scheme, result.contrast, result.permissions) == ("dark", "more", ("geolocation",))
    assert result.privacy_policy is configuration.privacy_policy


def test_sites_may_ask_for_permissions_like_in_any_browser():
    assert "permissions" not in launch().context_options()
    assert launch(NativeConfiguration(permissions=("camera",))).context_options()["permissions"] == ["camera"]


def test_language_is_set_for_the_whole_browser_not_only_for_documents():
    for headless in (False, True):
        result = launch(headless=headless)
        assert "locale" not in result.context_options()
        assert {"--lang=pl-PL", "--accept-lang=pl-PL,pl,en-US,en"} <= set(result.launch_arguments())


DEVICE = GlintDevice(text_gamma=185, text_contrast=40, threads=8, memory=16)


def test_device_is_chosen_once_and_differs_between_profiles(tmp_path):
    chosen = []
    for index in range(30):
        root = tmp_path / str(index)
        root.mkdir()
        first = profile_device(root)
        assert first.valid and profile_device(root) == first
        assert [path.name for path in root.iterdir()] == [DEVICE_FILE]
        chosen.append(first)
    assert len(set(chosen)) > 20


@pytest.mark.parametrize("threads", [2, 4, 6, 12, 64])
def test_claimed_hardware_never_exceeds_the_computer(tmp_path, threads):
    for index in range(20):
        root = tmp_path / str(index)
        root.mkdir()
        assert profile_device(root, host_threads=threads).threads <= max(4, threads)


@pytest.mark.parametrize("content", ["", "{", "[]", '{"text_gamma": 180}',
                                     '{"text_gamma": 900, "text_contrast": 5, "threads": 8, "memory": 16}',
                                     '{"text_gamma": 180, "text_contrast": 5, "threads": 8, "memory": 4}',
                                     '{"text_gamma": true, "text_contrast": 5, "threads": 8, "memory": 16}'])
def test_damaged_device_is_replaced_once(tmp_path, content):
    (tmp_path / DEVICE_FILE).write_text(content, encoding="utf-8")
    repaired = profile_device(tmp_path)
    assert repaired.valid and profile_device(tmp_path) == repaired


def test_device_arguments_yield_to_an_explicit_policy():
    arguments = launch(device=DEVICE).launch_arguments()
    assert {"--text-gamma=1.85", "--text-contrast=0.4", "--camouflow-hardware-concurrency=8", "--camouflow-device-memory=16"} <= set(arguments)
    policy = NativePrivacyPolicy(text_tuning="gamma-1400", cpu_limit=2, memory_limit=4)
    object.__setattr__(policy, "require_verified_runtime", lambda admission=None: None)
    arguments = replace(launch(device=DEVICE), privacy_policy=policy).launch_arguments()
    assert [a for a in arguments if a.startswith(("--text-", "--camouflow-"))] == [
        "--camouflow-hardware-concurrency=2", "--camouflow-device-memory=4", "--text-gamma=1.4"]


def test_hidden_browser_has_an_ordinary_name_and_screen():
    hidden = launch(headless=True, screen=(1536, 864, 40, 1.25)).launch_arguments()
    assert {"--camouflow-native-user-agent", "--window-size=1536,824", "--window-position=0,0",
            "--screen-info={1920x1080 workAreaBottom=50 devicePixelRatio=1.25}"} <= set(hidden)
    assert "--start-maximized" not in hidden
    visible = launch(screen=(1536, 864, 40, 1.25)).launch_arguments()
    assert "--start-maximized" in visible and not any(a.startswith(("--screen-info", "--camouflow-native-user-agent")) for a in visible)


def test_a_hidden_window_of_glint_1_3_is_maximized_as_a_visible_one():
    hidden = launch(headless=True, screen=(1536, 864, 40, 1.25), hidden_maximized=True).launch_arguments()
    assert "--start-maximized" in hidden and not any(a.startswith(("--window-size", "--window-position")) for a in hidden)
    assert "--screen-info={1920x1080 workAreaBottom=50 devicePixelRatio=1.25}" in hidden


def test_host_screen_is_plausible():
    width, height, taskbar, scale = host_screen()
    assert width >= 1024 and height >= 600 and 0 <= taskbar < height / 2 and 0.5 <= scale <= 5


def test_an_unfinished_first_start_does_not_block_the_profile(tmp_path):
    data = tmp_path / "native"
    (data / "Default").mkdir(parents=True)
    (data / "Default/Preferences").write_text("{}")
    (data / "camouflow-native.json").write_text("{}")
    moved = set_aside_unfinished(data)
    assert moved.name == "native-unfinished-1" and (moved / "Default/Preferences").exists() and list(data.iterdir()) == []
    assert set_aside_unfinished(data) is None  # an empty folder is a new profile


@pytest.mark.parametrize("files", [("Last Version", "Default/Preferences"), ("camouflow-native.json",), ()])
def test_a_working_or_new_profile_is_never_moved(tmp_path, files):
    data = tmp_path / "native"
    for name in ("Default", *files):
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        if name != "Default":
            (data / name).write_text("159.0.8154.113")
    before = sorted(path.name for path in data.rglob("*")) if data.exists() else []
    assert set_aside_unfinished(data) is None and (sorted(path.name for path in data.rglob("*")) if data.exists() else []) == before


def test_a_used_profile_without_its_version_is_left_for_the_engine_to_explain(tmp_path):
    data = tmp_path / "native"
    (data / "Default/Network").mkdir(parents=True)
    for name in ("Default/Network/Cookies", "Default/History"):
        (data / name).write_text("x")
    (data / "Default/Preferences").write_text("x" * 30_000)
    assert set_aside_unfinished(data) is None and data.exists()


def test_privacy_switches_of_reviewed_builds_do_not_stop_the_ordinary_glint():
    from app.core.glint_launch import usable_settings
    from app.core.native.privacy import NativePrivacyPolicy
    for change in ({"cpu_limit": 4}, {"fonts": ["Arial"]}, {"restrict_webrtc": True}, {"unknown": 1}):
        settings, dropped = usable_settings({"binary_source": "explicit", "headless": True, "privacy_policy": change})
        assert dropped and settings == {"binary_source": "explicit", "headless": True, "privacy_policy": {}}
        managed = {"binary_source": "managed", "privacy_policy": change}
        assert usable_settings(managed) == (managed, False)
    plain = {"privacy_policy": NativePrivacyPolicy().to_dict()}
    assert usable_settings(plain) == (plain, False) and usable_settings({}) == ({}, False)


def test_a_display_scale_is_not_mixed_with_a_given_page():
    scale = "--force-device-scale-factor=1.25"
    assert scale in launch(extra_arguments=(scale, "--x")).launch_arguments()
    for given in (NativeConfiguration(width=1200, height=800), NativeConfiguration(environment="mobile_web", width=390, height=844, device_scale_factor=3.0), NativeConfiguration(device_scale_factor=2)):
        arguments = launch(given, extra_arguments=(scale, "--x")).launch_arguments()
        assert scale not in arguments and "--x" in arguments


def test_sign_ins_that_were_brought_survive_a_broken_first_start(tmp_path):
    from app.core.glint_launch import claim_folder, set_aside_unfinished
    folder = tmp_path / "native"
    (folder / "Default").mkdir(parents=True)
    for name in ("camouflow-session.bin", "site-storage-to-import.bin", "native-runtime.lock"):
        (folder / name).write_text(name)
    aside = set_aside_unfinished(folder)
    assert {path.name for path in folder.iterdir()} == {"camouflow-session.bin", "site-storage-to-import.bin"}
    assert (aside / "camouflow-session.bin").exists() and claim_folder(folder)


def test_a_window_that_the_person_has_placed_is_not_maximized_again(tmp_path):
    import json
    from dataclasses import replace

    from app.core.glint_launch import for_launch, window_was_placed
    from app.core.native.configuration import NativeConfiguration

    launch = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False)
    assert "--start-maximized" in launch.launch_arguments() and "--start-maximized" not in replace(launch, placed=True).launch_arguments()
    settings = tmp_path / "Default/Preferences"
    settings.parent.mkdir()
    assert not window_was_placed(tmp_path)
    small = {"left": 100, "top": 50, "right": 1100, "bottom": 750, "maximized": False}
    for place, expected in ((small, True), ({**small, "maximized": True}, False), ({**small, "right": 200}, False), ({}, False), (None, False)):
        settings.write_text(json.dumps({"browser": {"window_placement": place}}), encoding="utf-8")
        assert window_was_placed(tmp_path) is expected
    settings.write_text("broken", encoding="utf-8")
    assert not window_was_placed(tmp_path)


def test_a_vpn_set_in_windows_keeps_webrtc_inside():
    result = replace(launch(proxied=False), behind_computer_proxy=True)
    assert WEBRTC in result.launch_arguments() and (result.locale, result.timezone) == ("en-US", "Europe/Warsaw")  # nothing else changes


@pytest.mark.parametrize("address, script, expected", [({}, "", False), ({"http": "http://127.0.0.1:10809"}, "", True), ({}, "http://127.0.0.1:10810/pac", True)])
def test_the_proxy_of_windows_is_noticed(monkeypatch, address, script, expected):
    import contextlib
    import winreg

    from app.core import dead_proxy
    monkeypatch.setattr(dead_proxy, "getproxies_registry", lambda: address)
    monkeypatch.setattr(winreg, "OpenKey", lambda *_: contextlib.nullcontext())

    def value(_key, _name):
        if not script:
            raise FileNotFoundError
        return script, 1
    monkeypatch.setattr(winreg, "QueryValueEx", value)
    assert dead_proxy.set_in_windows() is expected
