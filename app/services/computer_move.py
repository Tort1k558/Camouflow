"""Many profiles to another computer: one folder of archives there, the whole folder back here."""

from __future__ import annotations

import json
import logging
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from app.services import profile_cache
from app.services.profile_backup import export_profile, restore_profile
from app.storage import db

LOGGER = logging.getLogger(__name__)
SUFFIX = ".camouflow.zip"
Failed = List[Tuple[str, str]]


def _size(root: Path, without: tuple) -> int:
    return sum(path.stat().st_size for path in root.rglob("*")
               if path.is_file() and not any(path.is_relative_to(folder) for folder in without))


def save(names: List[str], folder: Path, told: Callable[[int, int], None] = lambda done, total: None) -> Tuple[int, Failed]:
    """Sign-ins, passwords, proxies and settings of every profile. One that fails does not stop the others."""
    if not folder.is_dir():
        raise ValueError("Select an existing output directory")
    done, failed = 0, []
    for number, name in enumerate(names):
        told(number, len(names))
        try:
            root = db.profile_dir_for_email(name).resolve()
            without = tuple(profile_cache.caches(root))
            if root.exists() and _size(root, without) > shutil.disk_usage(folder).free:
                raise ValueError("Not enough free space in the selected folder")
            export_profile(name, folder / f"{db._safe_profile_name(name)[:80]}-{uuid.uuid4().hex[:8]}{SUFFIX}", True, True, without, scenarios=False)
            done += 1
        except Exception as error:
            LOGGER.warning("Profile was not archived: %s", type(error).__name__)
            failed.append((name, str(error)))
    return done, failed


def _inside(path: Path) -> Dict[str, Any]:
    with zipfile.ZipFile(path) as archive:
        if archive.getinfo("profile.json").file_size > 64 * 1024 * 1024:
            raise ValueError("Archive exceeds safety limits")
        return json.loads(archive.read("profile.json"))


def _name_in(path: Path) -> str:
    return str(_inside(path)["profile"]["name"]).strip()


def _archives(folder: Path) -> Tuple[List[Tuple[str, Path]], List[Path], Failed]:
    """Name and archive, the newest copy of a profile first; older copies of the same profile; what is not an archive."""
    found, failed = [], []
    for path in sorted(folder.glob("*.zip")):
        try:
            inside = _inside(path)
            made = inside.get("made") if isinstance(inside.get("made"), dict) else {}
            found.append((str(inside["profile"]["name"]).strip()[:70], -float(made.get("at") or path.stat().st_mtime), str(made.get("place") or ""), path))
        except Exception:
            failed.append((path.name, "This is not a profile archive"))
    kept, older, seen = [], [], set()
    for name, _, place, path in sorted(found, key=lambda row: (row[0].casefold(), row[1], row[3].name)):
        if place and (place, name) in seen:
            older.append(path)
            continue
        seen.add((place, name))
        kept.append((name, path))
    return kept, older, failed


def older_copies(folder: Path) -> int:
    return len(_archives(folder)[1])


def originals(planned: Dict[Path, str]) -> Dict[str, str]:
    """Name in the archive -> name here."""
    return {_name_in(path): name for path, name in planned.items()}


def plan(folder: Path) -> Tuple[Dict[Path, str], Failed]:
    """Archive -> name of the new profile. A name that is taken gets a number: nothing is ever replaced."""
    if not folder.is_dir():
        raise ValueError("Select an existing directory")
    taken = {str(account["name"]).casefold() for account in db.db_get_accounts()}
    planned = {}
    archives, _, failed = _archives(folder)
    for original, path in archives:
        name, number = original, 2
        while name.casefold() in taken or db.checked_profile_dir_for_email(name).exists():
            name, number = f"{original} ({number})", number + 1
        taken.add(name.casefold())
        planned[path] = name
    return planned, failed


def restore(planned: Dict[Path, str], told: Callable[[int, int], None] = lambda done, total: None) -> Tuple[int, Failed]:
    done, failed = 0, []
    for number, (path, name) in enumerate(planned.items()):
        told(number, len(planned))
        try:
            restore_profile(path, name)
            done += 1
        except Exception as error:
            LOGGER.warning("Archive was not restored: %s", type(error).__name__)
            failed.append((path.name, str(error)))
    return done, failed
