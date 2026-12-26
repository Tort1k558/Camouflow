"""Only an oversized list leaves the cache of uBlock; settings and own filters stay."""
import sqlite3

import pytest

from app.core import ublock_cache
from app.core.ublock_cache import _key

SCHEMA = """
CREATE TABLE database(name TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE object_data(object_store_id INTEGER NOT NULL, key BLOB NOT NULL, index_data_values BLOB, file_ids TEXT, data BLOB NOT NULL, PRIMARY KEY (object_store_id, key)) WITHOUT ROWID;
CREATE TABLE file(id INTEGER PRIMARY KEY, refcount INTEGER NOT NULL);
CREATE TRIGGER object_data_delete_trigger AFTER DELETE ON object_data FOR EACH ROW WHEN OLD.file_ids IS NOT NULL BEGIN SELECT update_refcount(OLD.file_ids, NULL); END;
CREATE TRIGGER file_update_trigger AFTER UPDATE ON file FOR EACH ROW WHEN NEW.refcount = 0 BEGIN DELETE FROM file WHERE id = OLD.id; END;
"""


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(ublock_cache, "TOO_BIG", 100)
    return tmp_path


def database(profile, records, name="webExtensions-storage-local"):
    """records: key -> size of its own file, or None for a record inside the database."""
    folder = profile / "storage/default/moz-extension+++1/idb/9.files"
    folder.mkdir(parents=True)
    connection = sqlite3.connect(folder.with_suffix(".sqlite"))
    connection.executescript(SCHEMA)
    connection.execute("INSERT INTO database VALUES (?)", (name,))
    for number, (key, size) in enumerate(records.items(), 1):
        connection.execute("INSERT INTO object_data VALUES (1, ?, NULL, ?, ?)", (_key(key), f".{number}" if size else None, 10 if size else b"value"))
        if size:
            connection.execute("INSERT INTO file VALUES (?, 1)", (number,))
            (folder / str(number)).write_bytes(b"x" * size)
    connection.commit()
    connection.close()
    return folder


def content(folder):
    connection = sqlite3.connect(folder.with_suffix(".sqlite"))
    keys = {"".join(chr(letter - 1) for letter in key[1:]) for key, in connection.execute("SELECT key FROM object_data")}
    files = {str(row[0]) for row in connection.execute("SELECT id FROM file")}
    connection.close()
    assert files == {path.name for path in folder.iterdir()}
    return keys


def test_the_large_list_goes_and_the_rest_stays(profile):
    folder = database(profile, {"cache/urlhaus-1": 500, "cache/easylist": 50, "cache/selfie/staticMain": None, "user-filters": 700, "selectedFilterLists": None})
    assert ublock_cache.shrink(profile) == 500
    assert content(folder) == {"cache/easylist", "user-filters", "selectedFilterLists"}
    assert ublock_cache.shrink(profile) == 0


@pytest.mark.parametrize("records, name", [({"cache/easylist": 50, "cache/selfie/x": None}, "webExtensions-storage-local"), ({"cache/urlhaus-1": 500}, "another add-on")])
def test_healthy_profiles_and_other_add_ons_are_left_alone(profile, records, name):
    folder = database(profile, records, name)
    assert ublock_cache.shrink(profile) == 0 and content(folder) == set(records)


def test_a_failure_changes_nothing_and_does_not_stop_the_start(profile):
    folder = database(profile, {"cache/urlhaus-1": 500})
    connection = sqlite3.connect(folder.with_suffix(".sqlite"))
    connection.execute("CREATE TRIGGER broken BEFORE UPDATE ON file BEGIN SELECT RAISE(ABORT, 'no'); END")
    connection.commit()
    connection.close()
    assert ublock_cache.shrink(profile) == 0 and content(folder) == {"cache/urlhaus-1"}
    folder.with_suffix(".sqlite").write_bytes(b"not a database")
    assert ublock_cache.shrink(profile) == 0 and ublock_cache.shrink(profile / "missing") == 0
