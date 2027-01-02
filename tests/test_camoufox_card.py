"""A graphics vendor written in the settings of a Camoufox profile gives a card that Camoufox knows, always the same one."""
import pytest

pytest.importorskip("camoufox.webgl.sample")
from camoufox.webgl.sample import sample_webgl  # noqa: E402

from app.core.browser_launchers import card_of  # noqa: E402


@pytest.mark.parametrize("vendor", ["Intel", "NVIDIA", "AMD", "Google Inc. (Intel)"])
def test_known_vendors(vendor):
    pair = card_of("win", vendor)
    assert pair == card_of("win", vendor.lower()) and vendor.lower() in pair[0].lower()
    assert sample_webgl("win", *pair)


def test_the_card_of_the_profile_stays_and_an_unknown_one_is_refused():
    assert card_of("win", "intel", ("Google Inc. (Intel)", "mine")) == ("Google Inc. (Intel)", "mine")
    assert card_of("win", "Voodoo") is None and card_of("dos", "Intel") is None
