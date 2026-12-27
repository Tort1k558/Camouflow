"""Is there a real video card? Rented Windows servers have none, and Glint tells sites the truth about it.

On such a server every Glint profile shows SwiftShader, the drawing program of Chrome. People at home almost never have it.
Camoufox and CloakBrowser name a usual card there, so the program must not advise Glint.
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from typing import Iterable, List

MAKERS = {"1002", "1022", "10de", "8086", "5143", "4d4f4351"}  # AMD, NVIDIA, Intel, Qualcomm
_VENDOR = re.compile(r"ven_([0-9a-f]{4,8})", re.I)
_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def is_real(identifiers: Iterable[str]) -> bool:
    return any(found[1].lower() in MAKERS for text in identifiers if (found := _VENDOR.search(text)))


def _attached() -> List[str]:
    import ctypes
    from ctypes import wintypes

    class Device(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32), ("text", wintypes.WCHAR * 128),
                    ("flags", wintypes.DWORD), ("identifier", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]
    found, index = [], 0
    while True:
        device = Device()
        device.cb = ctypes.sizeof(device)
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
            return found
        found.append(device.identifier)
        index += 1


def _installed() -> List[str]:
    """Over a remote desktop Windows may list only the remote screen; the drivers are still known."""
    import winreg

    found = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _CLASS) as cards:
        for index in range(winreg.QueryInfoKey(cards)[0]):
            try:
                with winreg.OpenKey(cards, winreg.EnumKey(cards, index)) as card:
                    found.append(str(winreg.QueryValueEx(card, "MatchingDeviceId")[0]))
            except OSError:
                continue
    return found


@lru_cache(maxsize=1)
def has_video_card() -> bool:
    """True when in doubt: a warning without a reason is worse than none."""
    if sys.platform != "win32":
        return True
    try:
        known = [text for text in _attached() + _installed() if text]
        return is_real(known) or not known
    except Exception:
        return True
