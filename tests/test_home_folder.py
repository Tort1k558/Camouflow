"""The installer finds the profiles of a person who used an archive before."""
import pytest

from app import home_folder, updater
from app.storage import db


@pytest.mark.parametrize("packaged, beside, used, remembered", [
    (True, True, True, True), (True, True, False, False), (True, False, True, False), (False, True, True, False)])
def test_only_the_program_with_profiles_is_remembered(tmp_path, monkeypatch, packaged, beside, used, remembered):
    seen = []
    (tmp_path / "profiles" / "Shop-1" if used else tmp_path / "profiles").mkdir(parents=True)
    monkeypatch.setattr(updater, "installation", lambda: tmp_path if packaged else None)
    monkeypatch.setattr(db, "DATA_ROOT", tmp_path if beside else tmp_path / "elsewhere")
    monkeypatch.setattr(home_folder, "remember", seen.append)
    home_folder.remember_if_used()
    assert seen == ([tmp_path] if remembered else [])


def test_a_closed_registry_does_not_stop_the_program(tmp_path, monkeypatch):
    def refuse(folder):
        raise PermissionError("no")
    monkeypatch.setattr(updater, "installation", lambda: tmp_path)
    monkeypatch.setattr(db, "DATA_ROOT", tmp_path)
    (tmp_path / "profiles" / "Shop-1").mkdir(parents=True)
    monkeypatch.setattr(home_folder, "remember", refuse)
    home_folder.remember_if_used()
