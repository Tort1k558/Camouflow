"""The list of profiles is damaged, but the profiles are not: their folders with sign-ins lie where they were.

What can be read in the damaged file is newest and whole, with proxies. Then comes the copy. A folder that nobody has
named is matched with the names that the program has written elsewhere: a folder is made from its name, so a wrong
name cannot be taken for the right one.
"""
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import db

LOGGER = logging.getLogger(__name__)
_MARKED = re.compile(r"-[0-9a-f]{10}$")  # the letters of such a name are not in the folder, only its mark
TAGS = {True: "проверьте прокси", False: "check the proxy"}


def _lines(path: Optional[Path]) -> List[Dict[str, Any]]:
    """One profile lies in one line; a line that is cut or spoiled is left out."""
    found = []
    if path is not None and path.is_file():
        for line in path.read_bytes().split(b"\n"):
            try:
                row = json.loads(line.decode("utf-8").strip().rstrip(","))
            except ValueError:
                continue
            if isinstance(row, dict) and str(row.get("name") or "").strip():
                found.append(row)
    return found


def _texts(value: Any, out: set) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            _texts(key, out)
            _texts(item, out)
    elif isinstance(value, list):
        for item in value:
            _texts(item, out)
    elif isinstance(value, str):
        if value[:1] in "{[" and len(value) > 2:  # a list of proxies is kept as a text inside the settings
            try:
                _texts(json.loads(value), out)
                return
            except ValueError:
                pass
        if 0 < len(value) <= 200:
            out.add(value)


def _names() -> set:
    found: set = set()
    for name in ("settings.json", "run-history.json", "run-queue.json", "repeats.json"):
        for place in (db.SETTINGS_DIR / name, db.SETTINGS_DIR / "last-good" / name):
            try:
                _texts(json.loads(place.read_text(encoding="utf-8-sig")), found)
            except (OSError, ValueError):
                continue
    return found


def _folders_of(name: str) -> set:
    return {db._short_profile_folder(name).casefold(), db._full_profile_folder(name).casefold()}


def _engine(folder: Path) -> str:
    """The browser whose data was used last."""
    used = {}
    for engine, mark in (("native", folder / "native"), ("cloakbrowser", folder / "cloakbrowser"), ("camoufox", folder / "prefs.js")):
        try:
            used[engine] = max((item.stat().st_mtime for item in mark.iterdir()), default=0.0) if mark.is_dir() else mark.stat().st_mtime
        except OSError:
            continue
    return max(used, key=lambda engine: used[engine]) if used else "native"


def rescue(damaged: Path, copy: Optional[Path], russian: bool) -> Tuple[List[Dict[str, Any]], int, int]:
    """The list, how many of it are known by their folders only, and how many folders have no name."""
    found: Dict[str, Dict[str, Any]] = {}
    for row in [*_lines(copy), *_lines(damaged)]:  # the damaged file is newer
        found[db._name_key(str(row["name"]).strip())] = row
    taken = {folder for row in found.values() for folder in _folders_of(str(row["name"]).strip())}
    try:
        folders = [item for item in sorted(db.PROFILES_DIR.iterdir()) if item.is_dir() and not item.name.startswith(".") and not item.is_symlink() and not item.is_junction() and any(item.iterdir())]
    except OSError:
        folders = []
    left = [item for item in folders if item.name.casefold() not in taken]
    known = {folder: name for name in _names() for folder in _folders_of(name)} if left else {}
    alone = unnamed = 0
    for item in left:
        name = known.get(item.name.casefold()) or ("" if _MARKED.search(item.name) else item.name)
        if not name:
            unnamed += 1
            LOGGER.error("The folder %s has no name", item.name)
        elif db._name_key(name) not in found:
            found[db._name_key(name)] = {"name": name, "_browser_engine": _engine(item), "proxy_port": None, "proxy_host": "", "proxy_user": "", "proxy_password": "", "stage": TAGS[russian], db.PROXY_LOST: True}
            alone += 1
    return list(found.values()), alone, unnamed
