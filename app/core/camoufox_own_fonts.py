"""Camoufox for a profile that claims the system it runs on: without the fonts of other systems.

The browser brings four hundred font files of Windows, macOS and Linux and shows a page only those of a list. The list
itself is recognized (see camoufox_options), and without it a page finds Menlo and Monaco on Windows, 260 names
too many. An ordinary Firefox shows the fonts of the computer and one of its own. So does this copy of the browser:
all files are hard links, only the folder of fonts is left out.
"""

from __future__ import annotations

import logging
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

LOGGER = logging.getLogger(__name__)
FOLDER = "camouflow-own-fonts"
_lock = threading.Lock()
KEPT = {"twemojimozilla.ttf"}  # an ordinary Firefox has it, too


def _place(root: Path) -> Path:
    """Beside the folder of all browsers, on the same disk, where the wrapper does not look for versions."""
    for parent in root.parents:
        if parent.name.lower() == "browsers":
            return parent.parent / FOLDER / root.name
    return root.parent / FOLDER / root.name


def _link(source: Path, target: Path) -> None:
    try:
        os.link(source, target)
    except OSError:  # another disk or a file system without links
        shutil.copy2(source, target)


def _current(ready: Path, source: Path) -> bool:
    """A browser that was downloaded again has other files under the same name."""
    copy = ready / source.name
    return copy.is_file() and (os.path.samefile(copy, source) or copy.stat().st_size == source.stat().st_size and copy.stat().st_mtime_ns == source.stat().st_mtime_ns)


def _make(ready: Path, source: Path) -> None:
    root = source.parent
    fresh = ready.with_name(f"{ready.name}.{uuid.uuid4().hex[:8]}")
    for path in root.rglob("*"):
        inside = path.relative_to(root)
        if path.is_file() and (inside.parts[0].lower() != "fonts" or path.name.lower() in KEPT):
            (fresh / inside).parent.mkdir(parents=True, exist_ok=True)
            _link(path, fresh / inside)
    if ready.exists():
        ready.rename(ready.with_name(f"{ready.name}.old-{uuid.uuid4().hex[:8]}"))
    fresh.rename(ready)
    for other in ready.parent.iterdir():  # of other versions, but not one that another process is making now
        if other != ready and (".old-" in other.name or time.time() - other.stat().st_mtime > 3600):
            shutil.rmtree(other, ignore_errors=True)


def without_foreign_fonts(executable: str) -> Optional[str]:
    """The same browser in a folder of its own, or None when it cannot be made: then the original is used."""
    source = Path(executable)
    if not (source.parent / "fonts").is_dir() or FOLDER in source.parts:
        return None
    ready = _place(source.parent)
    with _lock:
        problem = ""
        for _ in range(20):  # scenarios work in processes of their own, so two may make it at the same moment
            try:
                if not _current(ready, source):
                    _make(ready, source)
                return str(ready / source.name)
            except OSError as error:
                problem = type(error).__name__
                time.sleep(0.1)
        if (ready / source.name).is_file():  # an older copy that is open and cannot be replaced now
            return str(ready / source.name)
        LOGGER.warning("Camoufox without foreign fonts could not be prepared: %s", problem)
        return None
