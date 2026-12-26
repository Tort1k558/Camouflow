"""Many profiles to another computer: one folder of archives there, the whole folder back here."""

from __future__ import annotations

import json
import logging
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Tuple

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


def _name_in(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        if archive.getinfo("profile.json").file_size > 64 * 1024 * 1024:
            raise ValueError("Archive exceeds safety limits")
        return str(json.loads(archive.read("profile.json"))["profile"]["name"]).strip()


def originals(planned: Dict[Path, str]) -> Dict[str, str]:
    """Name in the archive -> name here."""
    return {_name_in(path): name for path, name in planned.items()}


def plan(folder: Path) -> Tuple[Dict[Path, str], Failed]:
    """Archive -> name of the new profile. A name that is taken gets a number: nothing is ever replaced."""
    if not folder.is_dir():
        raise ValueError("Select an existing directory")
    taken = {str(account["name"]).casefold() for account in db.db_get_accounts()}
    planned, failed = {}, []
    for path in sorted(folder.glob("*.zip")):
        try:
            original = _name_in(path)[:70]
        except Exception:
            failed.append((path.name, "This is not a profile archive"))
            continue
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
