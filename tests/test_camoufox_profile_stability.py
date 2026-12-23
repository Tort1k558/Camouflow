"""A profile must look like the same computer on every launch."""
import json

import pytest

pytest.importorskip("camoufox")

from app.core.camoufox_profile_fingerprint import (  # noqa: E402
    _fingerprint_path, _webgl_pair_matches_user_agent, load_or_create_profile_fingerprint_bundle)

SYSTEMS = ("windows", "macos", "linux")
NOT_CONFIG = {"webgl_vendor", "webgl_renderer", "window.history.length"}


def browser_config(directory, system):
    """The exact configuration the browser receives, assembled by the wrapper."""
    from camoufox.utils import launch_options

    fingerprint, overrides, gpu = load_or_create_profile_fingerprint_bundle(directory, os_payload=system)
    options = launch_options(fingerprint=fingerprint, os=system, headless=True, i_know_what_im_doing=True,
                             config={key: value for key, value in overrides.items() if key not in NOT_CONFIG},
                             **({"webgl_config": gpu} if gpu else {}))
    parts = sorted((key for key in options["env"] if key.startswith("CAMOU_CONFIG_")), key=lambda key: int(key.rsplit("_", 1)[1]))
    return json.loads("".join(options["env"][key] for key in parts))


@pytest.fixture(autouse=True)
def installed_browser(monkeypatch):
    # The wrapper asks for the installed version and executable; neither is needed to build a configuration.
    import camoufox.utils as utils

    monkeypatch.setattr(utils, "installed_verstr", lambda *args, **kwargs: "152.0.4-beta.30")
    monkeypatch.setattr(utils, "launch_path", lambda *args, **kwargs: "camoufox.exe")
    monkeypatch.setattr(utils, "add_default_addons", lambda *args, **kwargs: None)


@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("attempt", range(3))
def test_every_launch_sends_the_same_configuration(tmp_path, system, attempt):
    first = browser_config(tmp_path, system)
    assert {"fonts", "voices", "canvas:seed", "audio:seed", "window.screenY"} <= set(first)
    for _ in range(2):
        again = browser_config(tmp_path, system)
        assert {key for key in first.keys() | again.keys() if first.get(key) != again.get(key)} == set()


@pytest.mark.parametrize("system", SYSTEMS)
def test_profile_saved_by_an_older_version_keeps_its_identity(tmp_path, system):
    before = browser_config(tmp_path, system)
    path = _fingerprint_path(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("fonts", "voices", "canvas:seed"):
        del data["overrides"][key]
    data["fingerprint"]["screen"].pop("screenY", None)
    path.write_text(json.dumps(data), encoding="utf-8")
    after = browser_config(tmp_path, system)
    drawn = {"fonts", "voices", "canvas:seed", "window.screenY"}
    assert {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)} <= drawn
    assert browser_config(tmp_path, system) == after


@pytest.mark.parametrize("saved", [None, 0])
def test_window_at_the_top_edge_does_not_move(tmp_path, monkeypatch, saved):
    """Zero is a legitimate position that the wrapper mistakes for a missing one."""
    import random

    browser_config(tmp_path, "windows")
    path = _fingerprint_path(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["fingerprint"]["screen"].update(screenX=300, screenY=saved, availHeight=1040, outerHeight=1000)
    path.write_text(json.dumps(data), encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(random, "randrange", lambda *args: 0)
        first = browser_config(tmp_path, "windows")
    assert all(browser_config(tmp_path, "windows")["window.screenY"] == first["window.screenY"] for _ in range(6))


def test_profiles_differ_from_each_other(tmp_path):
    configs = [browser_config(tmp_path / str(index), "windows") for index in range(4)]
    for key in ("canvas:seed", "audio:seed"):
        assert len({config[key] for config in configs}) == 4
    assert len({tuple(config["fonts"]) for config in configs}) > 1


def test_firefox_on_apple_silicon_reports_intel():
    firefox = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:152.0) Gecko/20100101 Firefox/152.0"
    assert _webgl_pair_matches_user_agent(firefox, "Apple M1, or similar")
    assert _webgl_pair_matches_user_agent(firefox, "Intel(R) HD Graphics, or similar")
    assert not _webgl_pair_matches_user_agent("Macintosh; ARM Mac OS X", "Intel(R) HD Graphics, or similar")


@pytest.mark.parametrize("damage", [{"fonts": []}, {"fonts": [1]}, {"voices": ["text"]}, {"canvas:seed": 0}, {"canvas:seed": True}])
def test_damaged_saved_values_are_replaced_once(tmp_path, damage):
    browser_config(tmp_path, "windows")
    path = _fingerprint_path(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["overrides"].update(damage)
    path.write_text(json.dumps(data), encoding="utf-8")
    repaired = browser_config(tmp_path, "windows")
    assert repaired["fonts"] and repaired["canvas:seed"]
    assert browser_config(tmp_path, "windows") == repaired
