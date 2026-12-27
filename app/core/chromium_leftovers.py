"""Files that Chromium leaves behind at every start and never reads again.

A statistics file of 4 MB stays in BrowserMetrics after each run. Chrome uploads and removes them; our browsers send
nothing, so nobody did. A task that repeats every 15 minutes made a profile larger by 380 MB a day.
"""

from __future__ import annotations

import logging
from pathlib import Path

LOGGER = logging.getLogger(__name__)
FOLDER = "BrowserMetrics"


def sweep(user_data: Path) -> int:
    """Before the start of a profile. Returns the freed bytes; never raises. A file in use stays where it is."""
    freed = 0
    try:
        folder = Path(user_data) / FOLDER
        if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
            return 0
        for path in folder.iterdir():
            if path.is_symlink() or path.suffix.lower() != ".pma" or not path.is_file():
                continue
            try:
                size = path.stat().st_size
                path.unlink()
                freed += size
            except OSError:
                continue
    except OSError:
        LOGGER.warning("Old statistics of the browser were not removed", exc_info=True)
    if freed > 64 * 2**20:
        LOGGER.info("Old statistics of the browser were removed: %d MB", freed // 2**20)
    return freed
