"""Windows of open profiles side by side on the screen.

Narrow windows turn sites into their phone version, and Chromium does not go below 500 points. So when the
windows do not fit next to each other, they lie one over another with the titles in sight.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

NARROWEST, LOWEST = 500, 440
STEP = 36
_CLASSES = ("Chrome_WidgetWin_1", "MozillaWindowClass")
_QUERY = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-CimInstance Win32_Process | "
          "Where-Object { $_.CommandLine -and $_.Name -in @('firefox.exe','camoufox.exe','chrome.exe','chromium.exe') } | Select-Object ProcessId,CommandLine)")
Box = Tuple[int, int, int, int]


def places(count: int, area: Box, scale: float = 1.0, narrowest: int = 0) -> List[Box]:
    """Left, top, width and height for every window; `narrowest` is what a window refused to go below."""
    left, top, width, height = area
    if count < 1:
        return []
    narrow = max(round(NARROWEST * scale), narrowest)
    low = min(height, narrow * LOWEST // NARROWEST)  # a page in a low strip is of no use
    fitting = [(columns, math.ceil(count / columns)) for columns in range(1, count + 1)
               if width // columns >= narrow and height // math.ceil(count / columns) >= low]
    if fitting:
        # The squarest windows; two on a wide screen stand side by side.
        columns, rows = min(fitting, key=lambda shape: (abs(math.log((width / shape[0]) / (height / shape[1]) / 1.2)), shape[1]))
        found = []
        for number in range(count):
            row, column = divmod(number, columns)
            across = count - row * columns if row == rows - 1 else columns  # the last row takes the whole width
            found.append((left + width * column // across, top + height * row // rows, width * (column + 1) // across - width * column // across,
                          height * (row + 1) // rows - height * row // rows))
        return found
    wide, high = min(width, max(narrow, width * 6 // 10)), max(low, height * 7 // 10)
    step = max(1, min(round(STEP * scale), (width - wide) // max(1, count - 1), (height - high) // max(1, count - 1)))
    return [(left + step * number, top + step * number, wide, high) for number in range(count)]


def _owners(folders: Dict[str, Path]) -> Dict[int, str]:
    """Process of a browser -> name of its profile."""
    text = subprocess.run(["powershell", "-NoProfile", "-Command", _QUERY], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    rows = json.loads(text or "[]")
    found = {}
    for row in rows if isinstance(rows, list) else [rows]:
        line = os.path.normcase(str(row.get("CommandLine") or "")).replace('"', " ") + " "
        for name, folder in folders.items():
            place = os.path.normcase(str(Path(folder).resolve()))
            if place + " " in line and "--type=" not in line:
                found[int(row["ProcessId"])] = name
    return found


def arrange(folders: Dict[str, Path]) -> int:
    """Put the main window of every open profile in its place, in the given order. Returns how many were moved."""
    if os.name != "nt" or not folders:
        return 0
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetClassNameW.argtypes = user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    for name in ("IsWindowVisible", "SetForegroundWindow", "GetDpiForWindow"):
        getattr(user, name).argtypes = [wintypes.HWND]
    owners, windows = _owners(folders), {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(window, _):
        process, kind, title, box = wintypes.DWORD(), ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(8), wintypes.RECT()
        user.GetWindowThreadProcessId(window, ctypes.byref(process))
        if process.value in owners and user.IsWindowVisible(window):
            user.GetClassNameW(window, kind, 64)
            user.GetWindowTextW(window, title, 8)
            user.GetWindowRect(window, ctypes.byref(box))
            if kind.value in _CLASSES and title.value:
                size = (box.right - box.left) * (box.bottom - box.top)
                name = owners[process.value]
                if name not in windows or size > windows[name][1]:  # not a small window that a site has opened
                    windows[name] = (window, size)
        return True

    user.EnumWindows(look, 0)
    order = [windows[name][0] for name in folders if name in windows]
    if not order:
        return 0
    area = wintypes.RECT()
    user.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)  # the screen without the taskbar
    scale = (user.GetDpiForWindow(order[0]) or 96) / 96
    edge = round(7 * scale)  # Windows draws an invisible border at three sides
    screen = (area.left, area.top, area.right - area.left, area.bottom - area.top)
    narrowest = 0
    for _ in range(3):
        wanted = places(len(order), screen, scale, narrowest)
        for window, (x, y, width, height) in zip(order, wanted):
            user.ShowWindow(window, 9)  # neither maximized nor minimized
            user.SetWindowPos(window, None, x - edge, y, width + 2 * edge, height + edge, 0x40)
        time.sleep(0.3)
        # Every profile has a display scale of its own, and its narrowest window is larger by it.
        real = []
        for window in order:
            user.GetWindowRect(window, ctypes.byref(area))
            real.append(area.right - area.left - 2 * edge)
        refused = [got for got, (_x, _y, width, _h) in zip(real, wanted) if got > width + 4]
        if not refused or max(refused) <= narrowest:
            break
        narrowest = max(refused)
    for window in reversed(order):  # the first one ends up in front
        user.SetForegroundWindow(window)
    return len(order)
