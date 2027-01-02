"""A power cut can leave a file empty or full of zeros. The program must start all the same, and say what happened.

A copy of every file is made when the program starts and when it ends. A damaged file is put aside, never deleted,
and its copy takes its place.
"""
import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import List, Optional

from . import db

LOGGER = logging.getLogger(__name__)
FILES = {"accounts.json": "the list of profiles", "settings.json": "settings, proxies and variables", "repeats.json": "repeating tasks",
         "run-history.json": "the history of runs", "run-queue.json": "the queue of runs"}
NOT_BACK = {"run-queue.json"}  # an old queue holds tasks that are done: a form could be sent twice
told: List[str] = []  # for the window, which opens later
ADVICE = "The data of your profiles is still on the disk, only their list is damaged. Do not create them again and delete nothing: tell us in the discussions on GitHub, and we will help to bring the list back"


def _good(path: Path) -> Optional[bool]:
    """None when it cannot be known now: no such file, or another program holds it. That is not damage."""
    try:
        return isinstance(json.loads(path.read_text(encoding="utf-8-sig")), (dict, list))
    except ValueError:  # also of a wrong encoding
        return False
    except OSError:
        return None


def _copies() -> Path:
    return db.SETTINGS_DIR / "last-good"


def keep() -> None:
    for name in FILES:
        source, target = db.SETTINGS_DIR / name, _copies() / name
        try:
            if name in NOT_BACK or not _good(source) or target.is_file() and target.read_bytes() == source.read_bytes():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            fresh = target.with_name(f"{name}.{os.getpid()}.tmp")
            shutil.copyfile(source, fresh)
            if _good(fresh):
                os.replace(fresh, target)
            fresh.unlink(missing_ok=True)
        except OSError:
            LOGGER.warning("No copy of %s was made", name, exc_info=True)


def _bring_back(damaged: Path, copy: Optional[Path], path: Path) -> bool:
    """The list of profiles is worth more trouble than the rest: see list_rescue."""
    from app.start_trouble import _russian

    from .list_rescue import TAGS, rescue

    try:
        russian = _russian()
        rows, alone, unnamed = rescue(damaged, copy, russian)
        if not rows:
            return False
        db._atomic_write_text(path, "[\n" + ",\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n]")  # as storage writes it, beside the damaged one
    except Exception:  # the plain way is still there
        LOGGER.exception("The list of profiles was not brought back")
        path.unlink(missing_ok=True)
        return False
    told.append(f"A failure has damaged {FILES['accounts.json']}. The damaged file is kept in the folder settings")
    told.append(f"Profiles found again: {len(rows)}")
    if alone:
        told.append(f"Found by their folders only: {alone}. Their proxies and notes are lost, and they have the tag «{TAGS[russian]}». They do not open until you set the proxy or save their settings without one: otherwise sites would see your own address")
    if unnamed:
        told.append(ADVICE)
    return True


def mend() -> List[str]:
    """Before anything reads the files. What to tell the person is returned and kept for the window."""
    told.clear()
    for name, what in FILES.items():
        path = db.SETTINGS_DIR / name
        if _good(path) is not False:
            continue
        try:
            aside = path.with_name(f"{path.stem}.damaged-{time.strftime('%Y%m%d-%H%M%S')}.json")
            os.replace(path, aside)
            LOGGER.error("%s was damaged and is now %s", name, aside.name)
            copy = _copies() / name
            if name == "accounts.json" and _bring_back(aside, copy if _good(copy) else None, path):
                continue
            if name not in NOT_BACK and _good(copy):
                made = time.strftime("%d.%m.%Y %H:%M", time.localtime(copy.stat().st_mtime))
                shutil.copyfile(copy, path)
                told.append(f"A failure has damaged {what}. Taken from the copy of {made}")
            else:
                told.append(f"A failure has damaged {what}. It starts empty; the damaged file is kept in the folder settings")
                if name == "accounts.json" and db.PROFILES_DIR.is_dir() and any(db.PROFILES_DIR.iterdir()):
                    told.append(ADVICE)
        except OSError:
            LOGGER.exception("%s is damaged and could not be put aside", name)
    keep()
    return list(told)
