"""Bookmarks that every profile gets on its bookmarks bar.

They are written into the files of a closed browser. Each is added to a profile once: one that a person has deleted
does not come back, and bookmarks of the person are never touched. Firefox creates its file at the first start, so
there the bookmarks appear from the second one. A new Glint profile is prepared by add_before_first_start.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, List, Tuple
from urllib.parse import urlsplit

from .start_pages import parse as parse_address

LOGGER = logging.getLogger(__name__)
KEY = "shared_bookmarks"
MARK = "camouflow-bookmarks.json"
FIRST = "camouflow-bookmarks-first"  # the bar is still to be shown, once the browser has made its settings
LIMIT = 200
Bookmark = Tuple[str, str]
_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def parse(text: str) -> List[Bookmark]:
    """"Name::address" or only an address in a line."""
    found: List[Bookmark] = []
    for number, line in enumerate(str(text or "").splitlines(), start=1):
        name, _, address = line.rpartition("::") if "::" in line and "[" not in line else ("", "", line)
        try:
            pages = parse_address(address)
        except ValueError:
            raise ValueError(f"Bookmark in line {number} is not an address") from None
        if not pages and name.strip():
            raise ValueError(f"Bookmark in line {number} is not an address")
        for url in pages:
            host = urlsplit(url).hostname or url
            if url not in [known for _, known in found]:
                found.append((name.strip()[:200] or host.removeprefix("www."), url))
    if len(found) > LIMIT:
        raise ValueError(f"Up to {LIMIT} bookmarks")
    return found


def text_of(bookmarks: List[Bookmark]) -> str:
    return "\n".join(f"{name}::{url}" for name, url in bookmarks)


def _full(url: str) -> str:
    """As browsers write it: with a slash after the host."""
    parts = urlsplit(url)
    return url if parts.path else url.replace(parts.netloc, parts.netloc + "/", 1)


def _write(path: Path, data: Any) -> None:
    temporary = path.with_name(f"{path.name}.camouflow-{uuid.uuid4().hex[:8]}")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _chromium(directory: Path, wanted: List[Bookmark]) -> None:
    place = directory / "Default"
    path, preferences = place / "Bookmarks", place / "Preferences"
    now = str(int((time.time() + 11644473600) * 1e6))

    def folder(number: int, name: str, guid: str) -> dict:
        return {"children": [], "date_added": now, "date_last_used": "0", "date_modified": "0", "guid": guid, "id": str(number), "name": name, "type": "folder"}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"roots": {"bookmark_bar": folder(1, "Bookmarks bar", "0bc5d13f-2cba-5d74-951f-3f233fe6c908"), "other": folder(2, "Other bookmarks", "82b081ec-3dd3-529c-8475-ab6c344590dd"),
                          "synced": folder(3, "Mobile bookmarks", "4cf2e351-0e85-532b-bb37-df045d8f8d0f")}, "version": 1}
    known, numbers = set(), [0]

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            known.add(node.get("url"))
            numbers.append(int(node["id"]) if str(node.get("id") or "").isdecimal() else 0)
            for child in node.get("children") or []:
                walk(child)
    for root in data["roots"].values():
        walk(root)
    bar = data["roots"]["bookmark_bar"]["children"]
    for name, url in wanted:
        if url not in known:
            numbers.append(max(numbers) + 1)
            bar.append({"date_added": now, "date_last_used": "0", "guid": str(uuid.uuid4()), "id": str(numbers[-1]), "name": name, "type": "url", "url": url})
    data.pop("checksum", None)  # of the old content; the browser counts it again
    place.mkdir(parents=True, exist_ok=True)
    _write(path, data)
    if (directory / FIRST).is_file():
        return  # with settings made here the browser would not take the profile for a new one and would skip its own first steps
    _show_bar(preferences)


def _show_bar(preferences: Path) -> None:
    settings = json.loads(preferences.read_text(encoding="utf-8")) if preferences.exists() else {}
    if "show_on_all_tabs" not in settings.get("bookmark_bar", {}):  # a person who has hidden the bar keeps it hidden
        settings.setdefault("bookmark_bar", {})["show_on_all_tabs"] = True
        _write(preferences, settings)


def _mozilla_hash(text: str) -> int:
    value = 0
    for byte in text.encode("utf-8")[:1500]:
        value = 0x9E3779B9 * ((value << 5 | value >> 27) & 0xFFFFFFFF ^ byte) & 0xFFFFFFFF
    return value


def url_hash(url: str) -> int:
    """The number by which Firefox finds an address in places.sqlite."""
    return ((_mozilla_hash(url.split(":", 1)[0]) & 0xFFFF) << 32) + _mozilla_hash(url)


def _firefox(directory: Path, wanted: List[Bookmark]) -> None:
    now = int(time.time() * 1e6)

    def guid() -> str:
        return "".join(secrets.choice(_LETTERS) for _ in range(12))
    base = sqlite3.connect(directory / "places.sqlite", timeout=2, isolation_level=None)
    try:
        base.execute("BEGIN IMMEDIATE")
        toolbar = base.execute("SELECT id FROM moz_bookmarks WHERE guid = 'toolbar_____'").fetchone()[0]
        position = base.execute("SELECT COALESCE(MAX(position), -1) FROM moz_bookmarks WHERE parent = ?", (toolbar,)).fetchone()[0]
        for name, url in wanted:
            parts = urlsplit(url)
            prefix, host = f"{parts.scheme}://", parts.netloc.rpartition("@")[2]
            row = base.execute("SELECT id FROM moz_places WHERE url_hash = ? AND url = ?", (url_hash(url), url)).fetchone()
            if row and base.execute("SELECT 1 FROM moz_bookmarks WHERE fk = ?", row).fetchone():
                continue
            if not row:
                base.execute("INSERT OR IGNORE INTO moz_origins (prefix, host, frecency) VALUES (?, ?, 0)", (prefix, host))
                origin = base.execute("SELECT id FROM moz_origins WHERE prefix = ? AND host = ?", (prefix, host)).fetchone()[0]
                row = (base.execute("INSERT INTO moz_places (url, rev_host, hidden, guid, url_hash, origin_id, frecency, recalc_frecency) VALUES (?, ?, 0, ?, ?, ?, -1, 1)",
                                    (url, (parts.hostname or "")[::-1] + ".", guid(), url_hash(url), origin)).lastrowid,)
            position += 1
            base.execute("INSERT INTO moz_bookmarks (type, fk, parent, position, title, dateAdded, lastModified, guid, syncStatus, syncChangeCounter) VALUES (1, ?, ?, ?, ?, ?, ?, ?, 1, 1)",
                         (row[0], toolbar, position, name, now, now, guid()))
            base.execute("UPDATE moz_places SET foreign_count = foreign_count + 1 WHERE id = ?", row)
        base.execute("COMMIT")
    finally:
        base.close()  # without COMMIT nothing has changed


def add(engine: str, directory: Path, profile_root: Path, bookmarks: List[Bookmark]) -> int:
    """How many were new for this profile. Never raises: a browser without them is better than none."""
    mark = Path(profile_root) / MARK
    try:
        ready = {"camoufox": "places.sqlite", "native": "Last Version"}.get(engine)
        if not bookmarks or ready and not (Path(directory) / ready).is_file():
            return 0
        first = Path(directory) / FIRST
        if first.is_file() and (Path(directory) / "Default/Preferences").is_file():
            first.unlink()
            _show_bar(Path(directory) / "Default/Preferences")
        given = json.loads(mark.read_text(encoding="utf-8")) if mark.is_file() else {}
        wanted = [(name, _full(url)) for name, url in bookmarks if _full(url) not in given.get(engine, [])]
        if not wanted:
            return 0
        (_firefox if engine == "camoufox" else _chromium)(Path(directory), wanted)
        given[engine] = [*given.get(engine, []), *(url for _, url in wanted)]
        _write(mark, given)
        return len(wanted)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error) as error:
        LOGGER.warning("Shared bookmarks were not added: %s", type(error).__name__)
        return 0


def add_before_first_start(directory: Path, profile_root: Path, bookmarks: List[Bookmark], version: Tuple[int, ...]) -> int:
    """The same for a Glint profile that has never been opened. `version` is of the browser that opens it now.

    Data without "Last Version" is refused by the engine, so the version is written first. A folder that already has
    data of a browser is left alone.
    """
    directory = Path(directory)
    try:
        if not bookmarks or directory.is_symlink() or any((directory / name).exists() for name in ("Last Version", "Default", "Local State")):
            return 0
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / "camouflow-native.json"
        if not marker.exists():
            if any(path.name != "native-runtime.lock" for path in directory.iterdir()):
                return 0
            marker.write_text(json.dumps({"engine": "camouflow-native", "schema": 1}), encoding="utf-8")
        (directory / FIRST).touch()
        (directory / "Last Version").write_text(".".join(map(str, version)), encoding="utf-8")
    except OSError as error:
        LOGGER.warning("Shared bookmarks were not added: %s", type(error).__name__)
        return 0
    return add("native", directory, profile_root, bookmarks)
