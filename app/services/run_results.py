"""Files that a run has made for the person: how many there are and how to show them."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import List, Tuple

from app.storage import db

TEXTS = {".json", ".jsonl", ".txt", ".log", ".md"}  # Notepad: many computers have no program for .json
KNOWN = {".csv", ".tsv", ".xlsx", ".png", ".jpg", ".jpeg", ".pdf"}  # opened by what the person uses for them


def files(artifacts: str) -> List[Path]:
    """Never outside of the folder with results, whatever the record says."""
    try:
        root = (Path(artifacts) / "results").resolve()
        if not artifacts or not root.is_dir() or not root.is_relative_to(db.OUTPUTS_DIR.resolve()):
            return []
        return sorted(path for path in root.rglob("*") if path.is_file() and path.resolve().is_relative_to(root))
    except (OSError, RuntimeError, ValueError):
        return []


@lru_cache(maxsize=1000)
def _count(artifacts: str, finished: float) -> int:
    return len(files(artifacts))


def count(job: dict) -> int:
    """For the lists, which are read again several times a second: a finished run is counted once."""
    artifacts, finished = str(job.get("artifacts") or ""), float(job.get("finished") or 0)
    return _count(artifacts, finished) if artifacts and finished else 0


def way(found: List[Path]) -> Tuple[str, Path]:
    """A file of another kind is only shown in its folder: a scenario can write anything, also a program."""
    if len(found) > 1:
        return "open", Path(os.path.commonpath([path.parent for path in found]))
    end = found[0].suffix.lower()
    return ("notepad" if end in TEXTS else "open" if end in KNOWN else "folder"), found[0]


def _has_program(path: Path) -> bool:
    """Without one Windows asks what to open the file with."""
    if os.name != "nt":
        return True
    import ctypes
    from ctypes import wintypes

    try:
        size, text = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
        failed = ctypes.windll.shlwapi.AssocQueryStringW(0, 2, path.suffix, None, text, ctypes.byref(size))  # ASSOCSTR_EXECUTABLE
        return not failed and Path(text.value).name.lower() != "openwith.exe"
    except (AttributeError, OSError):
        return True


def show(found: List[Path]) -> bool:
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices

    how, path = way(found)
    if how == "open" and path.suffix.lower() in {".csv", ".tsv"} and path.is_file() and not _has_program(path):
        how = "notepad"
    if os.name == "nt" and how == "notepad":
        subprocess.Popen([str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "notepad.exe"), str(path)], cwd=path.anchor)  # it stays open for hours and must not hold the folder of the program
        return True
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if how == "folder" else path)))
