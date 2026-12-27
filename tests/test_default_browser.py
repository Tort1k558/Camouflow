"""New profiles get Glint, old ones keep what they had."""
import pytest

from app.core import video_card
from app.storage import db


@pytest.mark.parametrize("saved, card, engine", [("", True, "native"), ("", False, "camoufox"), ("camoufox", True, "camoufox"), ("cloakbrowser", True, "cloakbrowser"), ("native", False, "native"), ("other", True, "native")])
def test_the_browser_of_a_new_profile(monkeypatch, saved, card, engine):
    monkeypatch.setattr(db, "db_get_setting", lambda key: saved)
    monkeypatch.setattr(video_card, "has_video_card", lambda: card)
    assert db.db_get_browser_engine() == engine


def test_an_old_profile_without_a_saved_browser_stays_in_camoufox(tmp_path, monkeypatch):
    from app.core import browser_interface
    monkeypatch.setattr(browser_interface, "checked_profile_dir_for_email", lambda name: tmp_path / name)
    monkeypatch.setattr(video_card, "has_video_card", lambda: True)
    assert browser_interface.BrowserInterface("old").browser_engine == "camoufox"
