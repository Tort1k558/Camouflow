"""The graphics card and scale of a Glint profile: believable, permanent, and only where the browser supports them."""
import json

import pytest

from app.core import glint_device, glint_launch
from app.core.glint_device import gpu_argument, gpu_choices, host_gpu, scale_choices, scaled_screen
from app.core.glint_install import supports_chrome_name, supports_whole_device
from app.core.glint_launch import DEVICE_FILE, GlintDevice, profile_device, whole_device_arguments

HOST = ("1002", "73df")


@pytest.fixture
def computer(monkeypatch):
    monkeypatch.setattr(glint_launch, "host_gpu", lambda: HOST)
    monkeypatch.setattr(glint_launch, "host_screen", lambda: (1920, 1080, 40, 1.0))


def test_a_card_is_replaced_only_within_its_generation():
    names = [name for _, name in gpu_choices(HOST)]
    assert "AMD Radeon RX 6700 XT" in names and len(names) >= 5 and all("RX 6" in name for name in names)
    assert gpu_choices(("10de", "ffff")) == [] == gpu_choices(("8086", "ffff")) == gpu_choices(("", ""))
    assert gpu_argument(HOST, "73ff:AMD Radeon RX 6600 XT") == "--camouflow-gpu=000073DF>000073FF>AMD Radeon RX 6600 XT"
    # The profile was copied to a computer with a card of another generation or maker.
    assert gpu_argument(("1002", "747e"), "73ff:AMD Radeon RX 6600 XT") == "" == gpu_argument(("10de", "2503"), "73ff:AMD Radeon RX 6600 XT")
    assert gpu_argument(HOST, "73ff:AMD Radeon RX 9999") == ""


def test_intel_cards_stay_within_one_architecture():
    # From third_party/dawn/src/dawn/gpu_info.json of Chromium 159: the high byte tells the architecture.
    architecture = {**dict.fromkeys((0x19, 0x31, 0x3E, 0x5A, 0x59, 0x87, 0x9B), "gen-9"), **dict.fromkeys((0x46, 0x4C, 0x49, 0x9A, 0xA7), "gen-12lp")}
    for group in glint_device._GENERATIONS["8086"]:
        assert len({architecture[int(device, 16) >> 8] for device in group}) == 1 and len(group) >= 4
    assert gpu_argument(("8086", "3e92"), "9bc5:Intel(R) UHD Graphics 630") == "--camouflow-gpu=00003E92>00009BC5>Intel(R) UHD Graphics 630"


def test_the_table_has_one_generation_per_card():
    seen = [(vendor, device) for vendor, groups in glint_device._GENERATIONS.items() for group in groups for device in group]
    assert len(seen) == len(set(seen)) and all(len(device) == 4 and device == device.lower() for _, device in seen)


def test_scales_leave_room_and_never_shrink_the_browser():
    assert set(scale_choices((1920, 1080, 40, 1.0))) == {0, 125, 150}
    assert set(scale_choices((1366, 768, 40, 1.0))) == {0}
    assert set(scale_choices((2560, 1440, 48, 1.5))) == {0, 175, 200}  # a 4K screen at 150%
    assert set(scale_choices((1745, 981, 36, 1.1))) == {0}  # a custom scale stays as it is
    assert scaled_screen((1920, 1080, 40, 1.0), 125) == (1536, 864, 32, 1.25) and scaled_screen((1920, 1080, 40, 1.0), 0) == (1920, 1080, 40, 1.0)


def test_an_old_profile_keeps_what_sites_already_know(tmp_path, computer):
    old = {"schema": 1, "text_gamma": 180, "text_contrast": 5, "threads": 4, "memory": 8}
    (tmp_path / DEVICE_FILE).write_text(json.dumps(old), encoding="utf-8")
    device = profile_device(tmp_path, whole=True)
    assert device == GlintDevice(180, 5, 4, 8) and whole_device_arguments(device, False) == ()
    assert json.loads((tmp_path / DEVICE_FILE).read_text(encoding="utf-8")) == old


def test_new_profiles_differ_and_stay_the_same(tmp_path, computer):
    cards, scales = set(), set()
    for index in range(60):
        root = tmp_path / str(index)
        root.mkdir()
        device = profile_device(root, whole=True)
        assert device.valid and profile_device(root, whole=True) == device == profile_device(root)
        cards.add(device.gpu)
        scales.add(device.scale)
    assert len(cards) >= 5 and scales == {0, 125, 150}
    plain = tmp_path / "plain"
    plain.mkdir()
    device = profile_device(plain)
    assert (device.gpu, device.scale) == ("", 0)


@pytest.mark.parametrize("change", [{"gpu": 5}, {"gpu": "x" * 81}, {"scale": 110}, {"scale": True}, {"scale": 50}, {"chrome": 1}])
def test_a_damaged_choice_is_made_again(tmp_path, computer, change):
    (tmp_path / DEVICE_FILE).write_text(json.dumps({"text_gamma": 180, "text_contrast": 5, "threads": 4, "memory": 8, **change}), encoding="utf-8")
    assert profile_device(tmp_path, whole=True).valid


def test_arguments(computer):
    device = GlintDevice(180, 5, 4, 8, gpu="73ef:AMD Radeon RX 6650 XT", scale=125)
    assert whole_device_arguments(device, False) == ("--camouflow-gpu=000073DF>000073EF>AMD Radeon RX 6650 XT", "--force-device-scale-factor=1.25")
    assert whole_device_arguments(device, True) == ("--camouflow-gpu=000073DF>000073EF>AMD Radeon RX 6650 XT",)
    assert whole_device_arguments(GlintDevice(180, 5, 4, 8, chrome=True), False) == ("--camouflow-chrome-brand",)


def test_the_name_is_given_at_creation_and_never_changes(tmp_path, computer):
    new, old = tmp_path / "new", tmp_path / "old"
    new.mkdir()
    old.mkdir()
    assert not profile_device(old, whole=True).chrome and not profile_device(old, whole=True, chrome=True).chrome
    assert profile_device(new, whole=True, chrome=True).chrome and profile_device(new).chrome


@pytest.mark.parametrize("content, expected", [('{"native_version": "1.1.0"}', True), ('{"native_version": "1.10.0"}', True), ('{"native_version": "2.0.0"}', True),
                                               ('{"native_version": "1.0.0"}', False), ('{"native_version": "x"}', False), ("{}", False), ("", False), (None, False)])
def test_only_a_browser_with_support_gets_them(tmp_path, content, expected):
    if content is not None:
        (tmp_path / "native-release.json").write_text(content, encoding="utf-8")
    assert supports_whole_device(tmp_path / "chrome.exe") is expected
    assert supports_chrome_name(tmp_path / "chrome.exe") is (expected and "1.1.0" not in content)


def test_the_card_of_this_computer_is_read():
    vendor, device = host_gpu()
    assert (vendor, device) == ("", "") or (len(vendor) == len(device) == 4)
