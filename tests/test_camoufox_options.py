import sys

import pytest

pytest.importorskip("camoufox")

from app.core import camoufox_options as subject  # noqa: E402
from app.core.browser_launchers import CamoufoxLaunchBuilder  # noqa: E402

AGENTS = {"win32": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:152.0)", "darwin": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:152.0)",
          "linux": "Mozilla/5.0 (X11; Linux x86_64; rv:152.0)"}


def options(agent, **extra):
    config = {"navigator.userAgent": agent, "fonts": ["Arial", "\u5b8b\u4f53"], "fonts:spacing_seed": 7, "padding": "x" * 5000, **extra}
    return {"headless": False, "env": subject.write_config({"PATH": "p", "CAMOU_CONFIG_9": "stale"}, config)}


def test_configuration_survives_splitting():
    env = options(AGENTS["win32"])["env"]
    assert env["PATH"] == "p" and "CAMOU_CONFIG_9" not in env and "CAMOU_CONFIG_2" in env
    assert all(len(value) <= subject.CHUNK for name, value in env.items() if name.startswith(subject.PREFIX))
    assert subject.read_config(env)["fonts"] == ["Arial", "\u5b8b\u4f53"]


@pytest.mark.parametrize("host", AGENTS)
@pytest.mark.parametrize("claimed", AGENTS)
def test_list_is_dropped_only_for_the_real_system(monkeypatch, host, claimed):
    monkeypatch.setattr(sys, "platform", host)
    source = options(AGENTS[claimed])
    before = subject.read_config(source["env"])
    after = subject.read_config(subject.with_own_fonts(source)["env"])
    expected = {key: value for key, value in before.items() if key != "fonts"} if host == claimed else before
    assert after == expected and subject.read_config(source["env"]) == before


def test_fonts_chosen_by_the_user_are_left_alone():
    kwargs = {"fonts": ["Arial"], "headless": False, "persistent_context": True}
    assert subject.finalize(kwargs) == {**kwargs, "firefox_user_prefs": subject.LAUNCH_PREFS}
    kwargs = {"headless": "virtual"}
    assert subject.finalize(kwargs) == {**kwargs, "firefox_user_prefs": subject.LAUNCH_PREFS}


@pytest.mark.parametrize("setting,saved,expected", [
    ([], False, subject.host_os()), ([], True, ["windows", "macos", "linux"]), ("macos", False, "macos"), (["linux"], True, "linux"),
])
def test_new_profiles_follow_this_computer_and_old_ones_keep_their_system(tmp_path, setting, saved, expected):
    if saved:
        (tmp_path / "camoufox_fingerprint.json").write_text("{}", encoding="utf-8")
    assert CamoufoxLaunchBuilder._target_systems(setting, tmp_path) == expected
