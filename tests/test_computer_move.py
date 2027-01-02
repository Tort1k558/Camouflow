"""Many profiles go into a folder and come back; one bad archive does not stop the rest."""
import zipfile

import pytest

from app.services import computer_move
from app.storage import db


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    accounts = []
    monkeypatch.setattr(db, "db_get_accounts", lambda: list(accounts))
    monkeypatch.setattr(db, "db_add_account", accounts.append)
    for name in ("Shop 1", "Shop 2"):
        accounts.append({"name": name, "_browser_engine": "cloakbrowser", "proxy_host": "10.0.0.1", "proxy_port": 1080})
        root = db.profile_dir_for_email(name) / "cloakbrowser/Default"
        (root / "Cache").mkdir(parents=True)
        (root / "Cache/page").write_bytes(b"x" * 5000)
        (root / "Cookies").write_text(name, encoding="utf-8")
    (tmp_path / "out").mkdir()
    monkeypatch.setattr(db, "db_get_scenarios", lambda: [db.Scenario("Mine", [{"action": "log", "value": "private step"}])])
    return accounts, tmp_path / "out"


def test_there_and_back_on_a_new_computer(store):
    accounts, out = store
    told = []
    assert computer_move.save(["Shop 1", "Shop 2"], out, lambda *step: told.append(step)) == (2, []) and told == [(0, 2), (1, 2)]
    for path in out.iterdir():
        with zipfile.ZipFile(path) as archive:
            assert not any("Cache" in name for name in archive.namelist())
            assert b"private step" not in archive.read("profile.json")  # a colleague gets the profile, not all scenarios
    accounts.clear()
    db.PROFILES_DIR.rename(db.PROFILES_DIR.with_name("old computer"))
    planned, unread = computer_move.plan(out)
    assert sorted(planned.values()) == ["Shop 1", "Shop 2"] and not unread and computer_move.restore(planned) == (2, [])
    assert {a["name"]: a["proxy_host"] for a in accounts} == {"Shop 1": "10.0.0.1", "Shop 2": "10.0.0.1"}
    assert (db.profile_dir_for_email("Shop 2") / "cloakbrowser/Default/Cookies").read_text(encoding="utf-8") == "Shop 2"


def test_existing_profiles_are_never_replaced(store):
    accounts, out = store
    computer_move.save(["Shop 1"], out)
    for expected in ("Shop 1 (2)", "Shop 1 (3)"):
        planned, _ = computer_move.plan(out)
        assert list(planned.values()) == [expected] and computer_move.restore(planned)[0] == 1
    assert (db.profile_dir_for_email("Shop 1") / "cloakbrowser/Default/Cookies").exists()


def test_one_failure_does_not_stop_the_rest(store):
    accounts, out = store
    done, failed = computer_move.save(["Shop 1", "gone", "Shop 2"], out)
    assert done == 2 and [name for name, _ in failed] == ["gone"]
    (out / "photo.zip").write_bytes(b"not an archive")
    planned, unread = computer_move.plan(out)
    assert len(planned) == 2 and unread == [("photo.zip", "This is not a profile archive")]
    broken = next(iter(planned))
    broken.write_bytes(b"damaged later")
    done, failed = computer_move.restore(planned)
    assert done == 1 and [name for name, _ in failed] == [broken.name]


def test_a_full_disk_is_told(store, monkeypatch):
    _, out = store
    from types import SimpleNamespace
    monkeypatch.setattr(computer_move.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    done, failed = computer_move.save(["Shop 1"], out)
    assert done == 0 and "free space" in failed[0][1] and not list(out.iterdir())


def test_the_newest_copy_of_a_profile_gets_its_name(store, monkeypatch):
    accounts, out = store
    marks = {}
    monkeypatch.setattr(db, "db_get_setting", marks.get)
    monkeypatch.setattr(db, "db_set_setting", marks.__setitem__)
    cookies = db.profile_dir_for_email("Shop 1") / "cloakbrowser/Default/Cookies"
    for text in ("old", "new"):
        cookies.write_text(text, encoding="utf-8")
        computer_move.save(["Shop 1"], out)
    accounts.clear()
    db.PROFILES_DIR.rename(db.PROFILES_DIR.with_name("old computer"))
    planned, unread = computer_move.plan(out)
    assert list(planned.values()) == ["Shop 1"] and not unread and computer_move.older_copies(out) == 1 and computer_move.restore(planned) == (1, [])
    assert cookies.read_text(encoding="utf-8") == "new" and len(list(out.glob("*.zip"))) == 2


def test_profiles_of_two_computers_with_one_name_both_come(store, monkeypatch):
    accounts, out = store
    for place in ("one", "two"):
        monkeypatch.setattr(db, "db_get_setting", lambda key, place=place: place if key == "workspace_mark" else None)
        computer_move.save(["Shop 1"], out)
    accounts.clear()
    db.PROFILES_DIR.rename(db.PROFILES_DIR.with_name("old computer"))
    assert sorted(computer_move.plan(out)[0].values()) == ["Shop 1", "Shop 1 (2)"] and computer_move.older_copies(out) == 0
