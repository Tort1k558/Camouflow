"""Give back the disk space of closed profiles.

Only copies of pages and compiled code go: the browser makes them again. Cookies, sign-ins, history, tabs,
extensions and everything that sites have stored stay. The caches of service workers are data of sites, too.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Iterable, List, Tuple

_CHROMIUM = ("Default/Cache", "Default/Code Cache", "Default/GPUCache", "Default/DawnGraphiteCache", "Default/DawnWebGPUCache",
             "GrShaderCache", "GraphiteDawnCache", "GPUPersistentCache", "ShaderCache")
FOLDERS = ("cache2", *(f"{engine}/{name}" for engine in ("cloakbrowser", "native") for name in _CHROMIUM))


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _size(folder: Path) -> int:
    total = 0
    for place, _, files in os.walk(folder, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(place, name)).st_size
            except OSError:
                pass
    return total


def caches(root: Path) -> List[Path]:
    """Cache folders of one profile; a link anywhere on the way is left alone."""
    if _is_link(root):
        return []
    found = []
    for name in FOLDERS:
        path, safe = root, True
        for part in name.split("/"):
            path = path / part
            safe = safe and not _is_link(path)
        if safe and path.is_dir():
            found.append(path)
    return found


def clear(roots: Iterable[Path]) -> Tuple[int, int]:
    """Bytes that became free, and the number of folders that something still holds."""
    freed = busy = 0
    for root in roots:
        for folder in caches(root):
            before = _size(folder)
            shutil.rmtree(folder, ignore_errors=True)
            left = _size(folder) if folder.exists() else 0
            freed += before - left
            busy += bool(left)
    return freed, busy


def words(size: int) -> str:
    return f"{size / 2**30:.1f} GB" if size >= 2**30 else f"{size / 2**20:.0f} MB"
