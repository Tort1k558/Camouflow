"""Take an oversized filter list out of the cache of uBlock in a Camoufox profile.

Versions before 0.9.7 let uBlock download its lists at every start. Some profiles got a very large one, and from then on
every start froze all pages for 12 seconds. The list is only a cache: without it uBlock takes the one it came with.
Settings and own filters of the person are other records of the same database and are not touched.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import List, Tuple

LOGGER = logging.getLogger(__name__)
TOO_BIG = 8 * 1024 * 1024  # healthy lists take up to 3 MB
DATABASES = ("uBlock0CacheStorage", "webExtensions-storage-local")


def _key(text: str) -> bytes:
    """How IndexedDB of Firefox writes a key of plain letters."""
    return b"\x30" + bytes(ord(letter) + 1 for letter in text)


CACHE, SELFIE = _key("cache/"), _key("cache/selfie/")


def _clean(database: Path, folder: Path, big: List[int]) -> int:
    """Remove the cache records that own the big files. Returns how many bytes were freed."""
    connection = sqlite3.connect(database, timeout=2, isolation_level=None)
    gone: List[int] = []

    def update_refcount(old, new):  # Firefox has a function of this name; here only deletions happen
        gone.extend(abs(int(part.strip("."))) for part in str(old or "").split() if part.strip(".").lstrip("-").isdigit())
        return None
    try:
        connection.create_function("update_refcount", 2, update_refcount)
        if connection.execute("SELECT name FROM database").fetchone()[0] not in DATABASES:
            return 0
        connection.execute("BEGIN IMMEDIATE")
        rows: List[Tuple[int, bytes, str]] = connection.execute("SELECT object_store_id, key, file_ids FROM object_data").fetchall()
        wanted = {f".{number}" for number in big}
        doomed = [(store, key) for store, key, files in rows if bytes(key).startswith(CACHE) and files in wanted]
        if not doomed:
            connection.execute("ROLLBACK")
            return 0
        doomed += [(store, key) for store, key, _ in rows if bytes(key).startswith(SELFIE)]  # a picture of all lists together
        connection.executemany("DELETE FROM object_data WHERE object_store_id = ? AND key = ?", doomed)
        for number in gone:
            connection.execute("UPDATE file SET refcount = refcount - 1 WHERE id = ?", (number,))
        left = {row[0] for row in connection.execute("SELECT id FROM file")}
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    freed = 0
    for number in set(gone) - left:
        path = folder / str(number)
        if path.is_file():
            freed += path.stat().st_size
            path.unlink()
    return freed


def shrink(profile: Path) -> int:
    """Before the start of a profile that nobody uses. Returns the freed bytes; never raises."""
    freed = 0
    try:
        for folder in Path(profile).glob("storage/default/moz-extension+++*/idb/*.files"):
            big = [int(path.name) for path in folder.iterdir() if path.name.isdigit() and path.is_file() and path.stat().st_size > TOO_BIG]
            database = folder.with_suffix(".sqlite")
            if big and database.is_file():
                freed += _clean(database, folder, big)
    except Exception:
        LOGGER.warning("The cache of uBlock was not cleaned", exc_info=True)
    if freed:
        LOGGER.info("An oversized filter list was removed from the cache of uBlock: %d MB", freed // 2**20)
    return freed
