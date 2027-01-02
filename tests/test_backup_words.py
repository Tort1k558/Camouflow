"""Wrong files given to a backup are refused in words of a person, and an agreed replacement is done."""
import zipfile

import pytest

from app.services import profile_backup
from app.ui.explain_error import explain


def test_an_agreed_file_is_replaced_only_by_a_ready_one(tmp_path, monkeypatch):
    target = tmp_path / "a.zip"
    target.write_bytes(b"old")
    monkeypatch.setattr(profile_backup, "export_profile", lambda name, path, *_: path.write_bytes(b"new"))
    profile_backup.export_over("a", target, True, True)
    assert target.read_bytes() == b"new" and [p.name for p in tmp_path.iterdir()] == ["a.zip"]

    def broken(name, path, *_):
        path.write_bytes(b"half")
        raise ValueError("no")
    monkeypatch.setattr(profile_backup, "export_profile", broken)
    with pytest.raises(ValueError):
        profile_backup.export_over("a", target, True, True)
    assert target.read_bytes() == b"new" and [p.name for p in tmp_path.iterdir()] == ["a.zip"]


@pytest.mark.parametrize("error, words", [(zipfile.BadZipFile("File is not a zip file"), "not copied completely"), (KeyError("manifest.json"), "not made by CamouFlow"), (EOFError(), "not copied completely")])
def test_a_wrong_archive_is_named(tmp_path, monkeypatch, error, words):
    def fail(*_):
        raise error
    monkeypatch.setattr(profile_backup, "_restore_profile", fail)
    with pytest.raises(ValueError, match=words):
        profile_backup.restore_profile(tmp_path / "x.zip", "a")


@pytest.mark.parametrize("error, words", [
    (FileNotFoundError(2, "No such file or directory", "C:\\\\a\\\\b.zip"), "The file or folder is not there any more: b.zip"), (PermissionError(13, "Permission denied", "D:/x/c.csv"), "Windows does not let the program use this: c.csv. Close"),
    (OSError(28, "No space left on device"), "There is no space left on the disk"), (FileExistsError(17, "File exists", "q.zip"), "There is a file with this name already: q.zip"), (FileNotFoundError(2, "No such file or directory", "D:/x/copy.zip.part"), "The file or folder is not there any more: copy.zip"), (OSError(22, "Invalid argument"), "[Errno 22] Invalid argument")])
def test_refusals_of_windows(error, words):
    assert explain(str(error)).startswith(words) and ".part" not in explain(str(error))


def test_a_refusal_after_the_beginning_of_a_sentence():
    said = explain("Cannot save diagnostics: [WinError 5] Access is denied: 'C:\\\\a\\\\logs.zip.part' -> 'C:\\\\a\\\\logs.zip'")
    assert said.startswith("Cannot save diagnostics: Windows does not let the program use this: logs.zip. Close")
