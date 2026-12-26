"""Text of the clipboard typed key by key into the window in front, with real key presses of Windows.

A page sees whether a password was pasted. These presses go the way of a real keyboard, so they are the same for
every browser and nothing is added to the page. Letters of another layout are typed after switching to it.
"""

from __future__ import annotations

import ctypes
import random
import sys
import time
from ctypes import wintypes
from typing import Callable, List, NamedTuple, Optional, Tuple

LIMIT = 1000  # a person who adds more has pasted it, and it would take minutes
PACE, HOLD, SHIFT_PAUSE = (0.05, 0.19), (0.03, 0.09), (0.02, 0.07)
SHIFT, CONTROL, MENU, CAPITAL, RETURN = 0x10, 0x11, 0x12, 0x14, 0x0D
LSHIFT, LCONTROL, RMENU = 0xA0, 0xA2, 0xA5
KEYUP, UNICODE, SCANCODE, EXTENDED = 2, 4, 8, 1
LANGUAGE_REQUEST = 0x50


class Key(NamedTuple):
    letter: str
    code: int  # 0: no installed layout has this letter
    shift: bool = False
    altgr: bool = False
    layout: int = 0


class _Keyboard(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("keyboard", _Keyboard), ("size", ctypes.c_byte * 32)]  # as large as the part for the mouse


class _Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("data", _Union)]


class _Process(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]


def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetKeyboardLayout.argtypes, user32.GetKeyboardLayout.restype = [wintypes.DWORD], ctypes.c_void_p
    user32.GetKeyboardLayoutList.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
    user32.VkKeyScanExW.argtypes, user32.VkKeyScanExW.restype = [wintypes.WCHAR, ctypes.c_void_p], ctypes.c_short
    user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
    user32.MapVirtualKeyExW.restype = wintypes.UINT
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    user32.GetAsyncKeyState.restype = user32.GetKeyState.restype = ctypes.c_short
    return user32


def clean(text: str) -> str:
    """Without the line break that comes along when a line is copied."""
    return text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def find_key(letter: str, layouts: List[int], scan: Callable[[str, int], int], dead: Callable[[int, int], bool]) -> Key:
    """The key of a letter in the first layout that has it: the current one goes first."""
    for layout in layouts:
        found = scan(letter, layout)
        code, state = found & 0xFF, found >> 8 & 0xFF
        if found == -1 or state not in (0, 1, 6, 7) or dead(code, layout):
            continue
        return Key(letter, code, bool(state & 1), bool(state & 6), layout)
    return Key(letter, 0)


class Desktop:
    """The keyboard and the window in front."""

    def __init__(self) -> None:
        self.user32 = _user32()

    def window(self) -> int:
        return int(self.user32.GetForegroundWindow() or 0)

    def owner(self, window: int) -> Tuple[int, int]:
        """Thread and process of a window."""
        pid = wintypes.DWORD()
        return self.user32.GetWindowThreadProcessId(window, ctypes.byref(pid)), pid.value

    def layout(self, window: int) -> int:
        return int(self.user32.GetKeyboardLayout(self.owner(window)[0]) or 0)

    def layouts(self, window: int) -> List[int]:
        rows = (ctypes.c_void_p * 32)()
        count = self.user32.GetKeyboardLayoutList(32, rows)
        current = self.layout(window)
        return [current, *(int(row) for row in rows[:count] if row and int(row) != current)]

    def scan(self, letter: str, layout: int) -> int:
        return self.user32.VkKeyScanExW(letter, layout) if len(letter.encode("utf-16-le")) == 2 else -1

    def dead(self, code: int, layout: int) -> bool:
        return bool(self.user32.MapVirtualKeyExW(code, 2, layout) & 0x80000000)

    def switch(self, window: int, layout: int) -> bool:
        if self.layout(window) == layout:
            return True
        # A busy browser reads the last letters later, and with the layout of that moment. Wait until it has answered.
        self.user32.SendMessageTimeoutW(window, 0, 0, 0, 0, 5000, ctypes.byref(ctypes.c_size_t()))
        time.sleep(0.15)
        self.user32.PostMessageW(window, LANGUAGE_REQUEST, 0, ctypes.c_ssize_t(layout).value)
        for _ in range(50):
            time.sleep(0.01)
            if self.layout(window) == layout:
                time.sleep(random.uniform(0.08, 0.2))
                return True
        return False

    def held(self) -> bool:
        """Keys of the shortcut that the person has not let go yet."""
        return any(self.user32.GetAsyncKeyState(code) & 0x8000 for code in (SHIFT, CONTROL, MENU, ord("B")))

    def _send(self, code: int, scan: int, flags: int) -> None:
        event = _Input(1)
        event.data.keyboard = _Keyboard(code, scan, flags, 0, 0)
        if self.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input)) != 1:
            raise OSError("Windows did not accept a key press")

    def key(self, code: int, layout: int, up: bool) -> None:
        extended = EXTENDED if code == RMENU else 0
        self._send(code, self.user32.MapVirtualKeyExW(code, 0, layout), extended | (KEYUP if up else 0))

    def letter(self, letter: str) -> None:
        data = letter.encode("utf-16-le")
        for flags in (UNICODE, UNICODE | KEYUP):
            for at in range(0, len(data), 2):
                self._send(0, int.from_bytes(data[at:at + 2], "little"), flags)


def _press(desktop, key: Key, caps: bool, pause: Callable[[float], None]) -> None:
    if not key.code:
        desktop.letter(key.letter)
        return
    shift = key.shift != (caps and key.letter.lower() != key.letter.upper())
    around = [*([LSHIFT] if shift else []), *([LCONTROL, RMENU] if key.altgr else [])]
    down: List[int] = []
    try:
        for code in around:
            desktop.key(code, key.layout, False)
            down.append(code)
            pause(random.uniform(*SHIFT_PAUSE))
        desktop.key(key.code, key.layout, False)
        down.append(key.code)
        pause(random.uniform(*HOLD))
    finally:  # a key must never stay down
        for code in reversed(down):
            desktop.key(code, key.layout, True)


def type_text(text: str, desktop, caps: bool = False, canceled: Callable[[], bool] = lambda: False, pause: Callable[[float], None] = time.sleep) -> bool:
    """True when everything was typed. Another window in front ends it: the rest must not go there."""
    def free() -> bool:
        """With a held Ctrl a letter would be a command of the browser."""
        for _ in range(300):
            if not desktop.held():
                return True
            pause(0.01)
        return False

    window = desktop.window()
    if not free():
        return False
    first = desktop.layout(window)
    try:
        for letter in clean(text):
            if not free() or canceled() or desktop.window() != window:
                return False
            if letter == "\n":  # a new line in a field; Enter alone would send a message
                key = Key(letter, RETURN, True, False, first)
                _press(desktop, key, False, pause)
            else:
                key = find_key(letter, desktop.layouts(window), desktop.scan, desktop.dead)
                if key.code and not desktop.switch(window, key.layout):
                    key = Key(letter, 0)
                if desktop.window() != window:
                    return False
                _press(desktop, key, caps, pause)
            pause(random.uniform(*PACE))
        return True
    finally:
        if desktop.window() == window:
            desktop.switch(window, first)


def parents() -> dict:
    """Process -> its parent, for the whole computer."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Process)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
    if snapshot in (None, wintypes.HANDLE(-1).value):
        return {}
    try:
        row, found = _Process(ctypes.sizeof(_Process)), {}
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(row))
        while more:
            found[row.pid] = row.parent
            more = kernel32.Process32NextW(snapshot, ctypes.byref(row))
        return found
    finally:
        kernel32.CloseHandle(snapshot)


def descends(pid: int, ancestor: int, tree: dict) -> bool:
    """Is it a program that `ancestor` started? The program itself is not."""
    seen = {pid}
    while pid in tree:
        pid = tree[pid]
        if pid == ancestor:
            return True
        if pid in seen:
            return False
        seen.add(pid)
    return False


def supported() -> Optional[Desktop]:
    return Desktop() if sys.platform == "win32" else None
