"""Open CamouFlow together with Windows. Off until the person turns it on; written only for this user."""

from __future__ import annotations

import os
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"  # what Task Manager writes
NAME = "CamouFlow"
BACKGROUND = "--background"


def command(program: Path) -> str:
    return f'"{program}" {BACKGROUND}'


def _read(place: str):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, place) as key:
            return winreg.QueryValueEx(key, NAME)[0]
    except OSError:
        return None


def _delete(place: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, place, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass


def enabled(program: Path) -> bool:
    """False for another copy of the program, and when the person has turned it off in Task Manager."""
    if os.name != "nt" or os.path.normcase(str(_read(RUN) or "")) != os.path.normcase(command(program)):
        return False
    state = _read(APPROVED)
    return not (isinstance(state, bytes) and state and state[0] & 1)


def set_enabled(program: Path, on: bool) -> None:
    import winreg

    if not on:
        _delete(RUN)
        return
    _delete(APPROVED)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command(program))
