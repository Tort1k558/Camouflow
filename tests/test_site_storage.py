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
    assert site_storage.waits(tmp_path, tmp_path / "new")  # until the browser has written it
    site_storage.forget(tmp_path, tmp_path / "new")
    assert not site_storage.waits(tmp_path, tmp_path / "new") and not (tmp_path / site_storage.STAGE).exists()
    base = tmp_path / "new/Default"
    assert (base / "Local Storage/leveldb/a.log").read_text() == "1" and (base / "Local Storage.previous/leveldb/a.log").read_text() == "2"
    assert (tmp_path / "new/Last Version").read_text() == "146.0.1.2"


def test_what_was_given_waits_until_it_is_written(tmp_path):
    import asyncio

    given = []

    class Page:
        async def route(self, *a): pass
        async def goto(self, origin, **k): self.origin = origin
        async def evaluate(self, script, items): given.append((self.origin, items))
        async def close(self): pass

    class Context:
        async def new_page(self): return Page()

    sites = [{"origin": f"https://{n}.test", "localStorage": [{"name": "n", "value": str(n)}]} for n in range(20)]
    site_storage.leave(tmp_path, sites)
    for _ in range(2):  # the computer was switched off in between
        given.clear()
        assert asyncio.run(site_storage.apply(tmp_path, Context(), None)) == 20 and sorted(given) == sorted((s["origin"], s["localStorage"]) for s in sites)
        assert site_storage.waits(tmp_path, tmp_path)
    site_storage.forget(tmp_path, tmp_path)
    assert not site_storage.waits(tmp_path, tmp_path) and asyncio.run(site_storage.apply(tmp_path, Context(), None)) == 0


def test_the_mark_of_an_orderly_exit(tmp_path):
    path = tmp_path / "Default/Preferences"
    assert not site_storage.closed_in_order(tmp_path)
    path.parent.mkdir()
    for text, expected in (('{"profile": {"exit_type": "Normal"}}', True), ('{"profile": {"exit_type": "Crashed"}}', False), ("{}", False), ("{", False)):
        path.write_text(text, encoding="utf-8")
        assert site_storage.closed_in_order(tmp_path) is expected
