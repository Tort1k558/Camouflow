"""Where the profiles of this person are, for the installer.

On Windows profiles live in the folder of the program. Someone who used an archive and then runs the installer would get
an empty program in another folder and think that the profiles are lost. The installer reads this and offers that folder.
"""

from __future__ import annotations

import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)
KEY = r"Software\CamouFlow"


def remember(folder: Path) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        winreg.SetValueEx(key, "Folder", 0, winreg.REG_SZ, str(folder))


def _has_profiles(folder: Path) -> bool:
    """Browser data and not the list: sign-ins of team profiles are on this computer too."""
    profiles = folder / "profiles"
    return profiles.is_dir() and any(item.is_dir() for item in profiles.iterdir())


def remember_if_used() -> None:
    """Only a packaged program with profiles beside it: an empty copy must not take the place of the real one."""
    from app import updater
    from app.storage import db

    try:
        folder = updater.installation()
        if folder is not None and db.DATA_ROOT == folder and _has_profiles(folder):
            remember(folder)
    except Exception as error:  # the program works without it
        LOGGER.warning("The folder of the program was not remembered: %s", type(error).__name__)
