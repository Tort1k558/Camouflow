import pytest

from app.storage import db

SHOP, ADS = "\u041c\u0430\u0433\u0430\u0437\u0438\u043d", "\u0420\u0435\u043a\u043b\u0430\u043c\u0430"


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "settings/accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(db, "_OLD_FOLDERS", {})
    (tmp_path / "settings").mkdir()
    (tmp_path / "profiles").mkdir()


def test_names_of_the_same_length_have_their_own_folders():
    for name in (SHOP, ADS, "\u5e97\u94fa", "\u5e7f\u544a"):
        db.db_add_account({"name": name})
    folders = {db.profile_dir_for_email(row["name"]).name for row in db.db_get_accounts()}
    assert len(folders) == 4 and all(folder.isascii() for folder in folders)


@pytest.mark.parametrize("name,folder", [("profile1", "profile1"), ("My shop", "My_shop"), ("a@b.com", "a_b.com"), ("", "profile")])
def test_english_names_keep_their_folders(name, folder):
    assert db.profile_dir_for_email(name).name == folder


def test_letter_case_does_not_make_another_folder():
    assert db.profile_dir_for_email(SHOP) == db.profile_dir_for_email(SHOP.upper())
    db.db_add_account({"name": SHOP})
    with pytest.raises(ValueError):
        db.db_add_account({"name": SHOP.upper()})


def old_profile(name, text):
    folder = db.PROFILES_DIR / db._old_profile_folder(name)
    folder.mkdir()
    (folder / "Cookies").write_text(text, encoding="utf-8")
    return folder


def test_existing_profile_moves_with_its_files_once():
    db.db_add_account({"name": SHOP})
    old = old_profile(SHOP, "session")
    db._move_old_profile_folders()
    assert not old.exists() and (db.profile_dir_for_email(SHOP) / "Cookies").read_text(encoding="utf-8") == "session"
    db.db_add_account({"name": ADS})
    db._move_old_profile_folders()
    assert not db.profile_dir_for_email(ADS).exists() and db.profile_dir_for_email(SHOP).exists()


def test_folder_in_use_is_kept_and_moved_later(monkeypatch):
    db.db_add_account({"name": SHOP})
    old, original = old_profile(SHOP, "session"), type(db.PROFILES_DIR).rename

    def busy(self, target):
        raise PermissionError("in use")
    monkeypatch.setattr(type(db.PROFILES_DIR), "rename", busy)
    db._move_old_profile_folders()
    assert db.profile_dir_for_email(SHOP) == old and db.profile_dir_for_email(ADS) != old
    monkeypatch.setattr(type(db.PROFILES_DIR), "rename", original)
    db._move_old_profile_folders()
    assert not old.exists() and (db.profile_dir_for_email(SHOP) / "Cookies").exists()


def test_files_without_a_profile_are_not_moved():
    old = old_profile(SHOP, "session")
    db._move_old_profile_folders()
    assert old.exists()


def test_many_profiles_are_added_with_the_same_rules(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    kept = [{"name": "Shop A"}]
    monkeypatch.setattr(db, "_load_accounts_raw", lambda strict=False: [dict(row) for row in kept])
    monkeypatch.setattr(db, "_save_accounts_raw", lambda rows: kept.__setitem__(slice(None), rows))
    for names, words in ((["shop a"], "Duplicate"), (["Shop_A"], "shares"), (["New 1", "New_1"], "shares"), (["CON"], "valid browser directory")):
        with pytest.raises(ValueError, match=words):
            db.db_add_accounts([{"name": name} for name in names])
        assert len(kept) == 1
    began = time.monotonic()
    db.db_add_accounts([{"name": f"Лавка {number}"} for number in range(2000)])
    assert len(kept) == 2001 and time.monotonic() - began < 5
