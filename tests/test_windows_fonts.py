"""New Glint profiles show the fonts of Windows only; profiles made before keep what sites have seen."""
import json

import pytest

from app.core import glint_install, glint_launch, windows_fonts
from app.core.native.configuration import NativeConfiguration


def test_the_list_is_what_the_browser_accepts():
    names = windows_fonts.FAMILIES
    assert "Arial" in names and "Segoe UI Emoji" in names and len(names) <= 400
    assert len({name.lower() for name in names}) == len(names) and len(",".join(names)) <= 16384
    assert all(name.isascii() and name == name.strip() and not set(name) & set(',"\\\\;') for name in names)


@pytest.mark.parametrize("version, expected", [("1.3.0", False), ("1.4.0", True), ("1.10.0", True), ("2.0", True)])
def test_only_a_browser_that_can(tmp_path, version, expected):
    (tmp_path / "native-release.json").write_text(json.dumps({"native_version": version}), encoding="utf-8")
    assert glint_install.supports_windows_fonts(tmp_path / "chrome.exe") is expected
    assert not glint_install.supports_windows_fonts(tmp_path / "elsewhere/chrome.exe")


def arguments(device, able):
    launch = glint_launch.for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False, device=device, fonts_can_be_hidden=able)
    return [argument for argument in launch.launch_arguments() if argument.startswith("--camouflow-font-families=")]


def test_new_profiles_hide_them_and_earlier_ones_do_not_change(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(), new.mkdir()
    before = glint_launch.profile_device(old, 8)  # made with an earlier browser
    path = old / glint_launch.DEVICE_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["windows_fonts"]  # as earlier versions wrote it
    path.write_text(json.dumps(data), encoding="utf-8")
    assert glint_launch.profile_device(old, 8, True, True, True) == before and not before.windows_fonts
    assert arguments(before, True) == []
    device = glint_launch.profile_device(new, 8, False, True, True)
    assert device.windows_fonts and glint_launch.profile_device(new, 8) == device
    assert arguments(device, True) == [windows_fonts.argument()]
    assert arguments(device, False) == []  # an earlier Glint would not know the switch
