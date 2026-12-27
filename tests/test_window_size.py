"""The program fits on the screens of ordinary notebooks."""
import pytest

from app.ui.window_size import FRAME, fitted

LEAST = (1180, 600)


@pytest.mark.parametrize("room, maximized", [((1920, 1040), False), ((2560, 1392), False), ((1366, 720), True), ((1536, 816), True), ((1280, 672), True), ((1920, 900), True)])
def test_it_opens_maximized_only_when_it_does_not_fit(room, maximized):
    width, height, tight = fitted((1460, 900), room, LEAST)
    assert tight is maximized and width + FRAME[0] <= room[0] and height + FRAME[1] <= room[1]
    assert tight or (width, height) == (1460, 900)


def test_it_is_never_smaller_than_the_pages_need():
    assert fitted((1460, 900), (1024, 560), LEAST) == (1180, 600, True)
