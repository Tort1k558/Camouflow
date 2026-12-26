"""Settings are remembered only while the file is the same."""
import json
import os

import pytest

from app.storage import db


@pytest.fixture
def file(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(db, "SETTINGS_FILE", path)
    return path


def test_own_and_foreign_changes_are_seen(file):
    assert db.db_get_setting("a") in (None, "")
    db.db_set_setting("a", "1")
    assert db.db_get_setting("a") == "1"
    db.db_set_setting("a", "2")
    assert db.db_get_setting("a") == "2"
    file.write_text(json.dumps({"a": "3"}), encoding="utf-8")  # another program, in place
    assert db.db_get_setting("a") == "3"
    other = file.with_name("other")
    other.write_text(json.dumps({"a": "4"}), encoding="utf-8")
    os.utime(other, ns=(file.stat().st_atime_ns, file.stat().st_mtime_ns))
    os.replace(other, file)  # the same size and time, but another file
    assert db.db_get_setting("a") == "4"
    file.unlink()
    assert db._load_settings() == {}


def test_a_caller_cannot_change_what_is_remembered(file):
    file.write_text(json.dumps({"a": "1", "b": {"c": []}}), encoding="utf-8")
    first = db._load_settings()
    first["a"] = "changed"
    first["b"]["c"].append(1)
    assert db._load_settings() == {"a": "1", "b": {"c": []}}


def test_a_damaged_file_is_not_hidden_by_the_memory(file):
    db.db_set_setting("a", "1")
    assert db.db_get_setting("a") == "1"
    file.write_text("{ damaged", encoding="utf-8")
    assert db._load_settings() == {}
    with pytest.raises(RuntimeError):
        db._load_settings(strict=True)
