"""Is there memory for one more browser?"""

from __future__ import annotations

import ctypes
import sys
from typing import Optional, Tuple

BROWSER_MB = 1500  # one browser with a few heavy pages, with something left for the rest of the computer


def memory_mb() -> Optional[Tuple[int, int]]:
    """Free and total memory, or None when it cannot be learned."""
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ("total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "extended")]
    status = Status(length=ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.free >> 20, status.total >> 20


def room_for_browser() -> bool:
    known = memory_mb()
    return known is None or known[0] >= BROWSER_MB
