"""A profile must keep working under other windows."""
import pytest

from app.core.camoufox_options import KEEP_DRAWING, LAUNCH_PREFS, finalize

NAME = "widget.windows.window_occlusion_tracking.enabled"


def test_every_launch_keeps_drawing_when_covered(monkeypatch):
    import camoufox.utils

    # The wrapper itself needs an installed browser, which a build server does not have.
    monkeypatch.setattr(camoufox.utils, "launch_options", lambda **given: {"env": {"CAMOU_CONFIG_1": "{}"}, "firefox_user_prefs": {**given["firefox_user_prefs"], "other": 1}})
    assert KEEP_DRAWING == {NAME: False}
    options = finalize({"headless": True, "os": "windows"})["from_options"]
    assert options["firefox_user_prefs"] == {**LAUNCH_PREFS, "other": 1}


@pytest.mark.parametrize("more", [{"fonts": ["Arial"]}, {"headless": "virtual"}])
def test_also_when_the_wrapper_prepares_the_options(more):
    given = {"os": "windows", **more}
    assert finalize(given)["firefox_user_prefs"] == LAUNCH_PREFS and LAUNCH_PREFS[NAME] is False and "firefox_user_prefs" not in given


def test_a_choice_of_the_person_wins():
    assert finalize({"fonts": ["Arial"], "firefox_user_prefs": {NAME: True, "a": 1}})["firefox_user_prefs"] == {**LAUNCH_PREFS, NAME: True, "a": 1}
