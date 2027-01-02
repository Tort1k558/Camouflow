"""A power cut can leave the settings of the browser cut or full of zeroes.

Chromium then shows a window that nobody sees behind the automation and waits, and with "Local State" the key of the
saved passwords is lost. So a readable copy is kept from every start and comes back before the next one.

A cleaning program can also take "Local State" away, or the key in it can be missing. The browser would make a new key,
and all saved passwords would stay locked with the old one.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import List

FILES = ("Local State", "Default/Preferences", "Default/Secure Preferences")
COPY = ".camouflow-good"


def _readable(path: Path) -> bool:
    try:
        return isinstance(json.loads(path.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        return False


def _key(path: Path) -> str:
    """The key of the saved passwords, still locked for this user of Windows."""
    try:
        return str(json.loads(path.read_text(encoding="utf-8"))["os_crypt"]["encrypted_key"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _return_key(path: Path, copy: Path) -> bool:
    """True when the file is gone or has lost its key, and the copy has it."""
    kept = _key(copy)
    if not kept or path.is_dir() or path.is_file() and (not _readable(path) or _key(path)):
        return False
    if not path.exists():
        shutil.copyfile(copy, path)
        return True
    state = json.loads(path.read_text(encoding="utf-8"))
    state["os_crypt"] = {**(state["os_crypt"] if isinstance(state.get("os_crypt"), dict) else {}), "encrypted_key": kept}
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(part, path)
    return True


def mend(directory: Path) -> List[str]:
    """Names of the files that were damaged. Such a file is set aside, never deleted."""
    damaged = []
    for name in FILES:
        path = Path(directory) / name
        copy = path.with_name(path.name + COPY)
        if path.is_symlink() or copy.is_symlink():
            continue
        if name == "Local State" and _return_key(path, copy):
            damaged.append(name)
        if not path.is_file():
            continue
        if _readable(path):
            part = copy.with_name(copy.name + ".part")
            shutil.copyfile(path, part)
            os.replace(part, copy)
            continue
        damaged.append(name)
        os.replace(path, path.with_name(path.name + ".damaged"))
        if _readable(copy):
            shutil.copyfile(copy, path)
    return damaged
