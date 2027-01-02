"""Damaged files of the program: put aside, taken from the copy, told."""
import pytest

from app.storage import files_care


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setattr(files_care.db, "SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(files_care.db, "PROFILES_DIR", tmp_path / "profiles")
    return tmp_path


@pytest.mark.parametrize("broken", [b"", b"\0" * 40, b'[\n{"name": "A"', b"\xff\xfe\xff", b"null"])
def test_profiles_come_back_from_the_copy(place, broken):
    (place / "accounts.json").write_text('[\n{"name": "A"}\n]', encoding="utf-8")
    assert files_care.mend() == []
    (place / "accounts.json").write_bytes(broken)
    told = files_care.mend()
    assert "the list of profiles" in told[0] and told[1] == "Profiles found again: 1" and files_care.told == told
    assert [row["name"] for row in files_care.json.loads((place / "accounts.json").read_text(encoding="utf-8"))] == ["A"]
    assert [item.read_bytes() for item in place.glob("accounts.damaged-*.json")] == [broken]


def test_without_a_copy_it_starts_empty_and_an_old_queue_never_comes_back(place):
    (place / "run-history.json").write_bytes(b"{")
    (place / "run-queue.json").write_text('{"jobs": [1]}', encoding="utf-8")
    assert "starts empty" in files_care.mend()[0] and not (place / "run-history.json").exists()
    assert not (place / "last-good" / "run-queue.json").exists()
    (place / "run-queue.json").write_bytes(b"\0")
    assert "the queue of runs. It starts empty" in files_care.mend()[0] and not (place / "run-queue.json").exists()


def test_a_damaged_file_never_replaces_a_good_copy(place):
    (place / "settings.json").write_text('{"a": "1"}', encoding="utf-8")
    files_care.keep()
    (place / "settings.json").write_bytes(b"{")
    files_care.keep()
    assert (place / "last-good" / "settings.json").read_text(encoding="utf-8") == '{"a": "1"}' and not list((place / "last-good").glob("*.tmp"))


def test_a_file_that_is_held_by_another_program_is_not_damaged(place, monkeypatch):
    (place / "settings.json").write_text("{}", encoding="utf-8")

    def held(self, **_):
        raise PermissionError("held")
    monkeypatch.setattr(files_care.Path, "read_text", held)
    assert files_care.mend() == [] and (place / "settings.json").exists()


def test_no_files_at_all(place):
    assert files_care.mend() == []


def test_profiles_that_are_still_on_the_disk_are_not_to_be_made_again(place):
    db_folder = files_care.db._short_profile_folder("Лавка")  # nobody has written this name anywhere
    (place / "accounts.json").write_bytes(b"\0")
    assert files_care.ADVICE not in files_care.mend()  # a program that was never used
    (place / "accounts.json").write_bytes(b"\0")
    (place / "profiles" / db_folder).mkdir(parents=True)
    (place / "profiles" / db_folder / "x").write_text("x", encoding="utf-8")
    assert files_care.mend()[-1] == files_care.ADVICE
