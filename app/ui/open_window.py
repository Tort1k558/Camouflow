"""A second start shows the window that is already open."""

from __future__ import annotations

import os
import re

_TITLE = re.compile(r"CamouFlow \d+\.\d+")
_RESTORE = 9


def _program(process: int) -> str:
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, process)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        text = ctypes.create_unicode_buffer(size.value)
        return os.path.normcase(text.value) if kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""
    finally:
        kernel.CloseHandle(handle)


def show_open_window() -> bool:
    """Only a window of the same program file: another copy has other profiles."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    for name in ("GetWindowTextW", "GetWindowThreadProcessId", "IsWindowVisible", "IsIconic", "ShowWindowAsync", "SetForegroundWindow"):
        getattr(user, name).argtypes = {"GetWindowTextW": [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], "ShowWindowAsync": [wintypes.HWND, ctypes.c_int],
                                        "GetWindowThreadProcessId": [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]}.get(name, [wintypes.HWND])
    own, found = _program(os.getpid()), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(window, _):
        title = ctypes.create_unicode_buffer(200)
        user.GetWindowTextW(window, title, 200)
        if user.IsWindowVisible(window) and _TITLE.match(title.value):
            process = wintypes.DWORD()
            user.GetWindowThreadProcessId(window, ctypes.byref(process))
            if process.value != os.getpid() and own and _program(process.value) == own:
                found.append(window)
        return True

    user.EnumWindows(look, 0)
    if not found:
        return False
    if user.IsIconic(found[0]):
        user.ShowWindowAsync(found[0], _RESTORE)
    user.SetForegroundWindow(found[0])
    return True
