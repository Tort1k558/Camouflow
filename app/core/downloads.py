"""Files that a person downloads in a profile.

The driver keeps them in a temporary folder under random names and deletes them when the browser closes.
Here every finished download is put into Downloads\\CamouFlow\\<profile> under its own name.
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Any, Callable, Optional

from app.storage import db

ARRIVE_SECONDS = 1  # for a small file that was clicked just before closing
FINISH_SECONDS = 8  # for writing files that have arrived


def downloads_root() -> Path:
    override = os.environ.get("CAMOUFLOW_DOWNLOADS_DIR")
    if override:
        return Path(override)
    from PyQt6.QtCore import QStandardPaths

    place = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return Path(place or Path.home() / "Downloads") / "CamouFlow"


def folder_for(profile: str) -> Path:
    return downloads_root() / db._full_profile_folder(profile)  # files that are already there keep their place


def file_name(suggested: str) -> str:
    """The name that the site gives, without what Windows does not accept."""
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', "_", str(suggested or "")).strip(" .")
    stem, dot, end = name.rpartition(".")
    if not dot or len(end) > 12:
        stem, end = name, ""
    name = (stem[:120].rstrip(" .") or "download") + (f".{end}" if end else "")
    return f"_{name}" if db._unsafe_windows_name(name) else name


def free_path(folder: Path, name: str) -> Path:
    """Never replaces a file: report.csv, report (1).csv and so on. The place is taken at once."""
    folder.mkdir(parents=True, exist_ok=True)
    stem, end = os.path.splitext(name)
    for number in range(10_000):
        path = folder / (f"{stem} ({number}){end}" if number else name)
        try:
            path.open("xb").close()
            return path
        except FileExistsError:
            continue
    raise OSError("Too many files with the same name")


class DownloadKeeper:
    """Lives in the event loop of the browser."""

    def __init__(self, profile: str, logger: Any, saved: Callable[[Path], None], failed: Callable[[str], None]) -> None:
        self._profile, self._logger, self._saved, self._failed = profile, logger, saved, failed
        self._context: Any = None
        self._saving: set = set()
        self._writing: set = set()
        self.begun = 0
        self.lost: list = []  # names of files that a task has not got

    def start(self, context: Any) -> None:
        self._context = context
        context.on("page", self._watch)
        for page in list(context.pages):
            self._watch(page)

    def _watch(self, page: Any) -> None:
        page.on("download", self._begin)

    async def arrived(self, seconds: float) -> bool:
        """A task waits for its files; a person who closes the browser does not."""
        if self._saving:
            await asyncio.wait(set(self._saving), timeout=seconds)
        return not self._saving

    def _begin(self, download: Any) -> None:
        self.begun += 1
        task = asyncio.ensure_future(self._keep(download))
        self._saving.add(task)
        task.add_done_callback(self._saving.discard)
        task.add_done_callback(self._writing.discard)

    async def _keep(self, download: Any) -> None:
        target: Optional[Path] = None
        name = file_name(download.suggested_filename)
        try:
            problem = await download.failure()  # waits until the download has ended
            if problem:
                self._logger.info("Download of %s in %s did not finish: %s", name, self._profile, problem)
                self.lost.append(name)
                return
            self._writing.add(asyncio.current_task())
            target = await asyncio.to_thread(free_path, folder_for(self._profile), name)
            await download.save_as(target)
            await asyncio.to_thread(self._mark, target)
        except asyncio.CancelledError:
            self._drop(target)
            raise
        except Exception as error:
            self._drop(target)
            self._logger.warning("Cannot keep the downloaded file %s of %s", name, self._profile, exc_info=True)
            why = "The browser was closed" if type(error).__name__ == "TargetClosedError" else type(error).__name__
            self.lost.append(name)
            self._failed(f"The file {name} was not saved: {why}")
            return
        self._saved(target)

    @staticmethod
    def _mark(path: Path) -> None:
        """As ordinary browsers do: Windows warns before it runs a program from the internet."""
        if os.name == "nt":
            try:
                Path(f"{path}:Zone.Identifier").write_text("[ZoneTransfer]\r\nZoneId=3\r\n", encoding="ascii", newline="")
            except OSError:
                pass  # a disk without such marks

    @staticmethod
    def _drop(path: Optional[Path]) -> None:
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    async def finish(self) -> None:
        """Before the browser closes: let files that have arrived be written. A download on its way is lost, as in any browser."""
        self._context = None
        if self._saving:
            await asyncio.wait(set(self._saving), timeout=ARRIVE_SECONDS)
        if self._writing:
            await asyncio.wait(set(self._writing), timeout=FINISH_SECONDS)
