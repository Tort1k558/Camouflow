"""Extensions of the moved profiles for another computer: without them the data of a wallet has nobody to open it.

They come switched off. An extension is code, and a person looks at it before it runs, as with Python steps of scenarios.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import shutil
import tempfile
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from app.core import extensions
from app.storage import db

LOGGER = logging.getLogger(__name__)
FILE = "camouflow-extensions.pack"
MAX_ITEMS = 100


def _manifest(folder: Path) -> Dict[str, Any]:
    return extensions._json(folder / "manifest.json")


def _used(names: Iterable[str]) -> List[Dict[str, Any]]:
    """What at least one of these profiles loads."""
    wanted, rows = set(names), extensions.items()
    result = []
    for account in db.db_get_accounts():
        if account.get("name") not in wanted:
            continue
        engine = str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")
        settings = account.get(db.browser_settings_key(engine)) or {}
        settings = json.loads(settings) if isinstance(settings, str) else settings
        chosen = settings.get("extension_choice") if isinstance(settings, dict) else None
        result += [row for row in rows if engine in row.get("engines", []) and extensions.is_used(row, chosen) and row not in result]
    return result


def _earlier(target: Path, known: set) -> List[Tuple[Dict[str, Any], bytes]]:
    """Extensions of an earlier copy in the same folder: the archives of their profiles lie there, too."""
    found: List[Tuple[Dict[str, Any], bytes]] = []
    if target.is_file():
        try:
            with zipfile.ZipFile(target) as pack:
                for number, entry in enumerate(json.loads(pack.read("index.json"))["items"][:MAX_ITEMS]):
                    if entry["id"] not in known:
                        found.append((entry, pack.read(f"{number}.zip")))
        except (OSError, ValueError, KeyError, TypeError, zlib.error, zipfile.BadZipFile) as error:
            LOGGER.warning("The earlier extensions were not read: %s", type(error).__name__)
    return found


def save(names: Iterable[str], folder: Path) -> int:
    """How many of these profiles' extensions were put there. The earlier file is replaced only by a whole new one."""
    index = []
    target = Path(folder) / FILE
    with tempfile.TemporaryDirectory(dir=folder, prefix="camouflow-") as place:
        draft = Path(place) / FILE
        with zipfile.ZipFile(draft, "w", zipfile.ZIP_STORED) as pack:
            for item in _used(names)[:MAX_ITEMS]:
                source = extensions._folder(item)
                if source is None:
                    continue
                former = [str(value) for value in item.get("former", [])]
                if not _manifest(source).get("key"):
                    former.append(extensions.path_id(source))  # its data in the profile lies under this id
                data = io.BytesIO()
                with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as one:
                    for path in sorted(source.rglob("*")):
                        if path.is_file() and not path.is_symlink():
                            one.write(path, path.relative_to(source).as_posix())
                pack.writestr(f"{len(index)}.zip", data.getvalue())
                index.append({"id": item["id"], "source": str(item.get("source") or ""), "former": former[-5:]})
            count = len(index)
            for entry, kept in _earlier(target, {item["id"] for item in index})[:MAX_ITEMS - count]:
                pack.writestr(f"{len(index)}.zip", kept)
                index.append(entry)
            pack.writestr("index.json", json.dumps({"schema": 1, "items": index}))
        if count:
            draft.replace(target)
    return count


def _add(entry: Dict[str, Any], data: bytes) -> bool:
    """True when the extension was not here before."""
    here = {item["id"]: item for item in extensions.items()}
    former = [str(value) for value in entry.get("former", []) if extensions._CHROME_ID.fullmatch(str(value))]
    identifier = str(entry["id"])
    if identifier not in here:
        origin = identifier.partition(":")[0]
        extensions.root().mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="ext-", dir=extensions.root()))
        try:
            extensions._unpack(data, folder)
            manifest = _manifest(folder)
            key = base64.b64decode(str(manifest.get("key") or ""), validate=True)
            if key.startswith(extensions.OWN_KEY):
                brought = str(manifest.pop("key"))
                if extensions._own_key(identifier, brought) != brought:  # this computer has had it before under an id of its own
                    former.append(extensions.chrome_id(key))
                (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            item = extensions._register(folder, "" if origin == "file" else origin, str(entry.get("source") or "")[:500], key if origin == "chromium" else b"")
            if item["id"] != identifier:
                extensions.remove(item["id"])
                raise ValueError  # something else under this name
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    with extensions._LOCK:
        rows = extensions._load()
        for row in rows:
            if row["id"] == identifier:
                if identifier not in here:
                    row["enabled"], row["brought"] = False, True
                known = list(dict.fromkeys([*row.get("former", []), *former]))[-5:]
                if known:
                    row["former"] = known
        extensions._save(rows)
    return identifier not in here


def restore(folder: Path) -> int:
    """How many were added. What is here already stays as it is."""
    path = Path(folder) / FILE
    if not path.is_file():
        return 0
    added = 0
    try:
        with zipfile.ZipFile(path) as pack:
            if pack.getinfo("index.json").file_size > 1024 * 1024:
                raise ValueError
            data = json.loads(pack.read("index.json"))
            if data["schema"] != 1 or not isinstance(data["items"], list):
                raise ValueError
            for number, entry in enumerate(data["items"][:MAX_ITEMS]):
                try:
                    if pack.getinfo(f"{number}.zip").file_size > extensions.MAX_PACKAGE * 2:
                        raise ValueError("The extension is too large")
                    added += _add(entry, pack.read(f"{number}.zip"))
                except (OSError, ValueError, KeyError, TypeError, binascii.Error, zipfile.BadZipFile) as error:
                    LOGGER.warning("An extension was not added: %s", type(error).__name__)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        raise ValueError(f"The file {FILE} cannot be read") from None
    return added
