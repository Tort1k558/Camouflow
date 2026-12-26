"""Reading finds the same folders as writing, and does not become slow with many profiles."""
import time

from app.storage import db

SCOPE = {"server_url": "https://camouflow.site", "team_id": "6f1f5b9e-6f0a-4a44-9b43-0e8a3b2f7c11", "profile_id": "0b0c3f9a-3a83-4b6e-8a8e-5d3a1c2b4d5e"}


def test_the_same_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path)
    monkeypatch.setattr(db, "_load_accounts_raw", lambda **_: [])
    for name in ("Shop 1", "a@b.c", "\u041c\u0430\u0433\u0430\u0437\u0438\u043d"):
        assert db.profile_storage_to_read(name) == db.checked_profile_storage(name)
    assert db.profile_storage_to_read("Shop", SCOPE) == db.checked_profile_storage("Shop", SCOPE)


def test_a_thousand_profiles(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path)

    def refuse(**_):
        raise AssertionError("reading a folder does not need the list of profiles")
    monkeypatch.setattr(db, "_load_accounts_raw", refuse)
    started = time.perf_counter()
    assert len({db.profile_storage_to_read(f"Profile {number}") for number in range(1000)}) == 1000
    assert time.perf_counter() - started < 1
