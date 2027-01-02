"""Deleted local profiles, kept with their browser files until they are restored or expire.

Browser files are found by the profile name. They must leave that place together with the profile,
otherwise the next profile with the same name continues the deleted one's sessions.
"""

from __future__ import annotations

import copy
import json
import logging
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.storage import db

LOGGER = logging.getLogger(__name__)
KEEP_DAYS = 30
FILES = "files"
ENTRY = "entry.json"


def _root() -> Path:
    return db.PROFILES_DIR.parent / "trash"


def _entry_dir(identifier: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", str(identifier or "")):
        raise ValueError("Unknown deleted profile")
    return _root() / identifier


def _storage(name: str) -> str:
    return db.profile_dir_for_email(name).name.casefold()


def _move_out(name: str, account: Optional[Dict[str, Any]]) -> Path:
    """Move the files of this name into a new trash entry."""
    entry = _root() / uuid.uuid4().hex
    entry.mkdir(parents=True)
    try:
        (entry / ENTRY).write_text(json.dumps({"name": name, "deleted_at": int(time.time()), "account": account}, ensure_ascii=False), encoding="utf-8")
        source = db.checked_profile_dir_for_email(name)
        if source.exists():
            source.rename(entry / FILES)
    except OSError as error:
        shutil.rmtree(entry, ignore_errors=True) if not (entry / FILES).exists() else None
        raise ValueError(f"Files of {name} are in use. Close its browser and try again") from error
    except BaseException:
        shutil.rmtree(entry, ignore_errors=True)
        raise
    return entry


def delete(name: str) -> None:
    with db._STORAGE_LOCK:
        account = next((row for row in db.db_get_accounts() if str(row.get("name") or "").lower() == name.lower()), None)
        if account is None:
            raise ValueError("Profile not found")
        name = str(account["name"])
        entry = _move_out(name, copy.deepcopy(account))
        try:
            db.db_delete_account(name)
        except BaseException:
            if (entry / FILES).exists():
                (entry / FILES).rename(db.profile_dir_for_email(name))
            shutil.rmtree(entry, ignore_errors=True)
            raise


def make_room(name: str) -> None:
    """Before creating a profile: files left by a deleted one with this name must not be reused."""
    name = str(name or "").strip()
    if not name:
        return
    with db._STORAGE_LOCK:
        folder = db.profile_dir_for_email(name)
        if not folder.is_dir() or any(_storage(str(row.get("name") or "")) == folder.name.casefold() for row in db.db_get_accounts()):
            return  # nothing is left, or the files belong to an existing profile
        if not any(folder.iterdir()):
            return
        _move_out(name, None)
        LOGGER.info("Moved leftover browser files away before creating a profile")


def items() -> List[Dict[str, Any]]:
    found = []
    root = _root()
    for folder in root.iterdir() if root.is_dir() else ():
        try:
            data = json.loads((folder / ENTRY).read_text(encoding="utf-8"))
            _entry_dir(folder.name)
            account = data.get("account")
            left = max(0, KEEP_DAYS - int((time.time() - int(data["deleted_at"])) // 86400))
            found.append({"id": folder.name, "name": str(data["name"]), "deleted_at": int(data["deleted_at"]), "leftover": account is None,
                          "days_left": left if account is not None else -1})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(found, key=lambda item: (-item["deleted_at"], [int(part) if part.isdigit() else part.casefold() for part in re.split(r"([0-9]+)", item["name"])]))


def _free_name(wanted: str) -> str:
    taken = {str(row.get("name") or "").lower() for row in db.db_get_accounts()}
    for number in range(1, 200):
        name = wanted if number == 1 else f"{wanted} ({number})"
        if name.lower() in taken:
            continue
        try:
            if not db.checked_profile_dir_for_email(name).exists():
                return name
        except ValueError:
            continue
    raise ValueError("Choose another name for the existing profile first")


def restore(identifier: str) -> str:
    """Return the profile to the list and give the name it has now."""
    entry = _entry_dir(identifier)
    with db._STORAGE_LOCK:
        try:
            data = json.loads((entry / ENTRY).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError("This deleted profile cannot be read") from error
        files = entry / FILES
        account = data.get("account")
        if account is None:
            engine = next((name for name in ("cloakbrowser", "native") if (files / name).is_dir()), "camoufox")
            account = {"name": data["name"], "_browser_engine": engine}
        name = _free_name(str(data["name"]))
        # The place in the proxy group was given back when the profile was deleted.
        account = {**account, "name": name, "proxy_pool": ""}
        target = db.profile_dir_for_email(name)
        if files.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            files.rename(target)
        try:
            db.db_add_account(account)
        except BaseException:
            if target.exists():
                target.rename(files)
            raise
        shutil.rmtree(entry, ignore_errors=True)
        return name


def remove(identifier: str) -> None:
    """Delete forever."""
    entry = _entry_dir(identifier)
    if entry.is_symlink() or entry.is_junction():
        raise ValueError("Unknown deleted profile")
    if entry.is_dir():
        shutil.rmtree(entry, ignore_errors=True)
        if entry.exists():
            raise ValueError("Some files are in use. Try again later")


def remove_expired() -> int:
    """Files that were found without a profile are never removed by themselves."""
    expired = [item["id"] for item in items() if not item["leftover"] and item["days_left"] == 0]
    for identifier in expired:
        try:
            remove(identifier)
        except ValueError:
            LOGGER.warning("An expired deleted profile was not removed")
    return len(expired)
