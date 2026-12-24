"""A profile must keep working under other windows."""
import pytest

from app.core.camoufox_options import KEEP_DRAWING, finalize

NAME = "widget.windows.window_occlusion_tracking.enabled"


def test_every_launch_keeps_drawing_when_covered():
    assert KEEP_DRAWING == {NAME: False}
    options = finalize({"headless": True, "os": "windows", "i_know_what_im_doing": True})["from_options"]
    assert options["firefox_user_prefs"][NAME] is False and len(options["firefox_user_prefs"]) > 1


@pytest.mark.parametrize("more", [{"fonts": ["Arial"]}, {"headless": "virtual"}])
def test_also_when_the_wrapper_prepares_the_options(more):
    given = {"os": "windows", **more}
    assert finalize(given)["firefox_user_prefs"] == KEEP_DRAWING and "firefox_user_prefs" not in given


def test_a_choice_of_the_person_wins():
    assert finalize({"fonts": ["Arial"], "firefox_user_prefs": {NAME: True, "a": 1}})["firefox_user_prefs"] == {NAME: True, "a": 1}
