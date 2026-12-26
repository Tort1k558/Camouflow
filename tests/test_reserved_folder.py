"""The remembered folder of a profile is the real one, also after the workspace changes."""
import os

from app.storage import db
from app.ui.bridge import operations


def test_the_folder_is_the_real_one(tmp_path, monkeypatch):
    for place in ("one", "two", "one"):
        monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / place)
        for name in ("Shop 1", "a@b.c", "\u041c\u0430\u0433\u0430\u0437\u0438\u043d", "a/b", "SHOP 1"):
            assert operations._folder(name) == os.path.normcase(os.path.abspath(db.profile_dir_for_email(name)))
    assert operations._folder("Shop 1") == operations._folder("SHOP 1")
