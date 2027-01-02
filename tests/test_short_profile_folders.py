"""Folders of profiles stay short enough for the files of sites, and the earlier long ones are moved."""
import json
import os

import pytest

from app.storage import db

SCOPE = {"server_url": "https://camouflow.site", "team_id": "7d8f0000-1111-4222-8333-444455556666", "profile_id": "03492ad9-7d8f-4761-8d66-4d65e333fa43"}
LONG = "Очень длинное название профиля для магазина на маркетплейсе номер два"


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "_OLD_FOLDERS", {})
    db.PROFILES_DIR.mkdir()

    def people(*names):
        db.ACCOUNTS_FILE.write_text(json.dumps([{"name": name} for name in names]), encoding="utf-8")
    return people


@pytest.mark.parametrize("name", [LONG, "x" * 200, "ivan.petrov." * 9])
def test_long_names_get_short_folders_of_their_own(place, name):
    assert len(db._safe_profile_name(name)) <= 40
    assert db._safe_profile_name(name) != db._safe_profile_name(name[:-1] + "ы")


@pytest.mark.parametrize("name", ["A", "ivan.petrov@example.com", "Почта", "Магазин на маркетплейсе"])
def test_ordinary_names_keep_their_folders(place, name):
    assert db._safe_profile_name(name) == db._full_profile_folder(name)


@pytest.mark.parametrize("name", [LONG, "shop-" * 20])
def test_a_long_folder_is_moved_with_its_files(place, name):
    place(name)
    old = db.PROFILES_DIR / db._full_profile_folder(name)
    (old / "native").mkdir(parents=True)
    (old / "native/Cookies").write_text("signed in", encoding="utf-8")
    db._move_old_profile_folders()
    db._move_old_profile_folders()
    assert not old.exists() and (db.profile_dir_for_email(name) / "native/Cookies").read_text(encoding="utf-8") == "signed in"


def test_a_folder_in_use_keeps_its_name_until_it_is_free(place, monkeypatch):
    place(LONG)
    old = db.PROFILES_DIR / db._full_profile_folder(LONG)
    old.mkdir()
    with monkeypatch.context() as busy:
        busy.setattr(type(old), "rename", lambda *_: (_ for _ in ()).throw(PermissionError()))
        db._move_old_profile_folders()
    assert db.profile_dir_for_email(LONG) == old
    old.rename(db.PROFILES_DIR / db._short_profile_folder(LONG))  # another process of the program has moved it since then
    assert db.profile_dir_for_email(LONG).is_dir()


def test_team_folders(place):
    short = db.profile_storage_to_read("Team", SCOPE)
    assert len(short.name) == 32
    import hashlib
    whole = hashlib.sha256(json.dumps(db.cloud_profile_scope(**SCOPE), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    long = short.with_name(whole)
    long.mkdir(parents=True)
    (long / "kept").write_text("1", encoding="utf-8")
    assert db.profile_storage_to_read("Team", SCOPE) == long
    db._move_long_team_folders()
    assert db.checked_profile_storage("Team", SCOPE) == short and (short / "kept").is_file() and not long.exists()


def test_a_path_after_an_ordinary_installation_is_short_enough(place, monkeypatch):
    monkeypatch.setattr(db, "PROFILES_DIR", type(db.PROFILES_DIR)(r"C:\Users\twenty.letters.name1\AppData\Local\Programs\CamouFlow\data\profiles"))
    for path in (db.profile_storage_to_read("Team", SCOPE), db.profile_dir_for_email(LONG), db.profile_dir_for_email("x" * 40)):
        assert len(str(path / "native").replace(os.sep, "/")) <= 126
