"""What sites keep outside cookies, on its way from the previous browser of a profile to Glint.

Many sites hold the sign-in in localStorage. Camoufox stores it in one small database per site, which can be read while
the browser is closed. CloakBrowser is Chromium like Glint, so its folders are simply copied.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List

from app.core import session_snapshot

LOGGER = logging.getLogger(__name__)
NAME = "site-storage-to-import.bin"
STAGE = "storage-for-glint"
VERSION = "Last Version"
# The last two hold the data of extensions, such as wallets: both browsers load an extension from the same folder, so it has the same id.
FOLDERS = ("Local Storage", "IndexedDB", "Local Extension Settings", "Sync Extension Settings")
MAX_SITES = 200
KEEP_SECONDS = 60  # Chromium writes localStorage to the disk with a delay
PAGES = 8  # at once: two hundred sites one after another took 18 seconds
MAX_BYTES = 32 * 1024 * 1024
Sites = List[Dict[str, Any]]


def unsnappy(data: bytes) -> bytes:
    """Raw Snappy, the format Firefox packs long values with. Damaged data raises ValueError."""
    size = shift = at = 0
    try:
        while True:
            byte = data[at]
            at += 1
            size |= (byte & 0x7F) << shift
            if byte < 0x80:
                break
            shift += 7
        if size > MAX_BYTES:
            raise ValueError("The value is too large")
        out = bytearray()
        while at < len(data):
            tag = data[at]
            at += 1
            kind = tag & 3
            if kind == 0:
                length = tag >> 2
                if length >= 60:
                    extra = length - 59
                    length = int.from_bytes(data[at:at + extra], "little")
                    at += extra
                length += 1
                if at + length > len(data):
                    raise ValueError("The value is cut")
                out += data[at:at + length]
                at += length
            else:
                if kind == 1:
                    length, offset = 4 + ((tag >> 2) & 7), (tag >> 5) << 8 | data[at]
                    at += 1
                else:
                    width = 2 if kind == 2 else 4
                    length, offset = (tag >> 2) + 1, int.from_bytes(data[at:at + width], "little")
                    at += width
                if not 0 < offset <= len(out):
                    raise ValueError("The value is damaged")
                for _ in range(length):  # a copy may overlap itself
                    out.append(out[-offset])
            if len(out) > size:
                raise ValueError("The value is damaged")
    except IndexError as error:
        raise ValueError("The value is cut") from error
    if len(out) != size:
        raise ValueError("The value is damaged")
    return bytes(out)


def _text(value: Any, conversion: int, compression: int) -> str:
    if isinstance(value, str):
        return value
    data = unsnappy(value) if compression == 1 else value
    return data.decode("utf-8" if conversion == 1 else "utf-16-le")


def read_firefox(directory: Path) -> Sites:
    """Sites used last come first. A site that cannot be read is skipped, the others are not lost."""
    files = [path for path in Path(directory).glob("storage/default/*/ls/data.sqlite") if "^" not in path.parent.parent.name]
    files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    result: Sites = []
    total = 0
    for path in files[:MAX_SITES]:
        try:
            base = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)
            try:
                origin = str(base.execute("SELECT origin FROM database").fetchone()[0])
                rows = base.execute("SELECT key, conversion_type, compression_type, value FROM data").fetchall()
            finally:
                base.close()
            if not origin.startswith(("https://", "http://")) or not rows:
                continue
            items = [{"name": str(key), "value": _text(value, conversion, compression)} for key, conversion, compression, value in rows]
        except (sqlite3.Error, ValueError, TypeError, OSError):
            LOGGER.warning("The storage of one site was not read")
            continue
        total += sum(len(item["name"]) + len(item["value"]) for item in items)
        if total > MAX_BYTES:
            break
        result.append({"origin": origin, "localStorage": items})
    return result


def leave(directory: Path, sites: Sites) -> None:
    """Sealed for this Windows user, as the snapshot beside it: these are sign-ins."""
    path = Path(directory) / NAME
    if not sites:
        path.unlink(missing_ok=True)
        return
    payload = json.dumps(sites, ensure_ascii=False).encode("utf-8", "surrogatepass")
    path.write_bytes(session_snapshot._dpapi(payload, True) if sys.platform == "win32" else payload)


def stage_chromium(source: Path, profile_root: Path) -> None:
    """Glint takes only a folder of its own, so the copy waits beside it until the browser starts."""
    stage = Path(profile_root) / STAGE
    shutil.rmtree(stage, ignore_errors=True)
    for name in FOLDERS:
        old = Path(source) / "Default" / name
        if old.is_dir():
            shutil.copytree(old, stage / name, ignore=shutil.ignore_patterns("LOCK"))
    version = Path(source) / VERSION
    if stage.is_dir() and version.is_file():
        shutil.copyfile(version, stage / VERSION)


def place(profile_root: Path, directory: Path) -> None:
    """Called while the browser is closed. What Glint had before stays beside it with another name."""
    stage, directory = Path(profile_root) / STAGE, Path(directory)
    if not stage.is_dir() or not (directory / "camouflow-native.json").exists():
        return
    if (stage / VERSION).is_file() and not (directory / VERSION).exists():
        shutil.copyfile(stage / VERSION, directory / VERSION)  # the engine refuses data of an unknown version
    for old in (path for path in stage.iterdir() if path.is_dir()):
        new = directory / "Default" / old.name
        if new.exists():
            previous = new.with_name(old.name + ".previous")
            shutil.rmtree(previous, ignore_errors=True)
            new.rename(previous)
        shutil.copytree(old, new)


def waits(profile_root: Path, directory: Path) -> bool:
    return (Path(directory) / NAME).exists() or (Path(profile_root) / STAGE).is_dir()


def closed_in_order(directory: Path) -> bool:
    """What Chromium itself says of its last exit; while it runs, and after a crash, the mark is Crashed."""
    try:
        data = json.loads((Path(directory) / "Default" / "Preferences").read_text(encoding="utf-8"))
        return data["profile"]["exit_type"] == "Normal"
    except (OSError, ValueError, KeyError, TypeError):
        return False


def forget(profile_root: Path, directory: Path) -> None:
    """The browser has written it to the disk: it was closed in order, or enough time has passed.

    Until then the storage waits on. A computer switched off a second after the first opening must not cost the sign-ins.
    """
    shutil.rmtree(Path(profile_root) / STAGE, ignore_errors=True)
    (Path(directory) / NAME).unlink(missing_ok=True)


async def apply(directory: Path, context: Any, logger: Any) -> int:
    """Give the waiting storage to the browser before any tab opens. Nothing goes to the network."""
    path = Path(directory) / NAME
    if not path.exists():
        return 0
    try:
        payload = path.read_bytes()
        sites = json.loads((session_snapshot._dpapi(payload, False) if sys.platform == "win32" else payload).decode("utf-8", "surrogatepass"))
    except (OSError, ValueError):
        path.unlink(missing_ok=True)
        logger.warning("The waiting storage of sites cannot be read and is dropped")
        return 0
    waiting, done = list(reversed(sites)), 0

    async def give() -> None:
        nonlocal done
        page = await context.new_page()
        try:
            await page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=""))
            while waiting:
                site = waiting.pop()
                try:
                    await page.goto(site["origin"], wait_until="domcontentloaded", timeout=10000)
                    await page.evaluate("items => { localStorage.clear(); for (const item of items) localStorage.setItem(item.name, item.value); }", site["localStorage"])
                    done += 1
                except Exception:
                    logger.warning("The storage of one site was not moved")
        finally:
            await page.close()

    await asyncio.gather(*(give() for _ in range(min(PAGES, len(sites)))), return_exceptions=True)
    return done
