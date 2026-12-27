"""The storage of sites is read from the previous browser."""
import sqlite3

import pytest

from app.core import site_storage


def test_snappy():
    assert site_storage.unsnappy(b"\x03\x08abc") == b"abc"
    assert site_storage.unsnappy(b"\x0a\x04ab\x11\x02") == b"ababababab"[:10]
    for bad in (b"", b"\x05\x08abc", b"\x03\x08ab", b"\x04\x01\x05", b"\xff\xff\xff\xff\x0f"):
        with pytest.raises(ValueError):
            site_storage.unsnappy(bad)


def make(root, folder, origin, rows):
    path = root / "storage/default" / folder / "ls"
    path.mkdir(parents=True)
    base = sqlite3.connect(path / "data.sqlite")
    base.execute("CREATE TABLE database(origin TEXT)")
    base.execute("INSERT INTO database VALUES (?)", (origin,))
    base.execute("CREATE TABLE data(key TEXT PRIMARY KEY, utf16_length INTEGER, conversion_type INTEGER, compression_type INTEGER, last_access_time INTEGER DEFAULT 0, value BLOB)")
    base.executemany("INSERT INTO data(key, conversion_type, compression_type, value) VALUES (?, ?, ?, ?)", rows)
    base.commit()
    base.close()


def test_firefox_sites_are_read_and_a_damaged_one_is_skipped(tmp_path):
    make(tmp_path, "https+++a.test", "https://a.test", [("t", 1, 0, "привет".encode()), ("w", 0, 0, "Ω".encode("utf-16-le")), ("s", 1, 1, b"\x03\x08abc"), ("e", 1, 0, "")])
    make(tmp_path, "https+++b.test", "https://b.test", [("t", 1, 1, b"\x09broken")])
    make(tmp_path, "https+++c.test^partitionKey=x", "https://c.test", [("t", 1, 0, b"1")])
    make(tmp_path, "moz-extension+++d", "moz-extension://d", [("t", 1, 0, b"1")])
    (site,) = site_storage.read_firefox(tmp_path)
    assert site["origin"] == "https://a.test"
    assert {item["name"]: item["value"] for item in site["localStorage"]} == {"t": "привет", "w": "Ω", "s": "abc", "e": ""}


def test_chromium_folders_are_copied_and_the_former_ones_are_kept(tmp_path):
    for place, text in (("old", "1"), ("new", "2")):
        folder = tmp_path / place / "Default/Local Storage/leveldb"
        folder.mkdir(parents=True)
        (folder / "a.log").write_text(text)
    (tmp_path / "old/Last Version").write_text("146.0.1.2")
    site_storage.stage_chromium(tmp_path / "old", tmp_path)
    site_storage.place(tmp_path, tmp_path / "new")
    assert (tmp_path / "new/Default/Local Storage/leveldb/a.log").read_text() == "2"  # not a folder of Glint yet
    (tmp_path / "new/camouflow-native.json").touch()
    site_storage.place(tmp_path, tmp_path / "new")
    site_storage.placed(tmp_path)
    assert not (tmp_path / site_storage.STAGE).exists()
    base = tmp_path / "new/Default"
    assert (base / "Local Storage/leveldb/a.log").read_text() == "1" and (base / "Local Storage.previous/leveldb/a.log").read_text() == "2"
    assert (tmp_path / "new/Last Version").read_text() == "146.0.1.2"
