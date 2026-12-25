"""Many profiles are changed in one write, completely or not at all."""
import json

import pytest

from app.storage import db


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    for name in ("Анна", "B", "C"):
        db.db_add_account({"name": name, "_notes": "line one\nline two"})
    return tmp_path / "accounts.json"


def test_the_file_has_one_profile_per_line_and_reads_back(store):
    text = store.read_text(encoding="utf-8")
    assert len(text.splitlines()) == 5 and "Анна" in text.splitlines()[1]
    assert [row["name"] for row in json.loads(text)] == [row["name"] for row in db.db_get_accounts()] == ["Анна", "B", "C"]


def test_files_of_older_versions_are_read(store):
    store.write_text(json.dumps([{"name": "Old", "stage": "x"}], indent=2), encoding="utf-8")
    db.db_update_account("Old", {"stage": "y"})
    assert db.db_get_accounts()[0]["stage"] == "y"
    db._save_accounts_raw([])
    assert db.db_get_accounts() == []


def test_many_are_changed_in_one_write(store, monkeypatch):
    writes, real = [], db._save_accounts_raw
    monkeypatch.setattr(db, "_save_accounts_raw", lambda rows: (writes.append(1), real(rows)))
    db.db_change_accounts({"анна": {"stage": "new"}, "C": {"stage": "new"}})
    assert writes == [1] and [row["stage"] for row in db.db_get_accounts()] == ["new", "", "new"]
    assert db.db_get_accounts()[0]["_notes"] == "line one\nline two"


@pytest.mark.parametrize("changes", [{"B": {"stage": "z"}, "Missing": {"stage": "z"}}, {"B": {"name": "C"}}])
def test_a_wrong_request_changes_nothing(store, changes):
    before = store.read_bytes()
    with pytest.raises(ValueError):
        db.db_change_accounts(changes)
    assert store.read_bytes() == before


def test_many_are_added_in_one_write_or_not_at_all(store, monkeypatch):
    writes, real = [], db._save_accounts_raw
    monkeypatch.setattr(db, "_save_accounts_raw", lambda rows: (writes.append(1), real(rows)))
    db.db_add_accounts([{"name": f"Shop {n}"} for n in range(5)])
    assert writes == [1] and len(db.db_get_accounts()) == 8
    before = store.read_bytes()
    for wrong in ("b", "New", "Shop:1"):  # taken; twice in the same request; the folder of another one
        with pytest.raises(ValueError):
            db.db_add_accounts([{"name": "New"}, {"name": "Shop_1"}, {"name": wrong}])
    assert store.read_bytes() == before
