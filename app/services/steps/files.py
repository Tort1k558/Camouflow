import asyncio
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict

from .base import StepResult

FILE_SECONDS = 600.0  # as long as a large file may take
AFTER_CLICK = 3.0  # a site may prepare a file before it sends it


class FileSteps:
    """An address that is a file: the browser downloads it and the page stays as it was."""

    def _beside_results(self, path: Path) -> None:
        """A file that the task has downloaded lies with its results, too. The same file, not a second one, when the disk is the same."""
        from app.core.downloads import free_path

        folder = self._run_artifact_dir
        if not folder:
            return
        target = free_path(Path(folder) / "results", path.name)
        try:
            target.unlink()
            try:
                os.link(path, target)
            except OSError:
                shutil.copy2(path, target)
        except OSError as error:
            self.logger.warning("The file %s is only in Downloads: %s", path.name, type(error).__name__)

    async def run_to_end(self, steps: list, name: str, **how: Any) -> tuple:
        """The steps, and then the files that they have asked for: the next page or the end would break them off."""
        keeper = getattr(self, "_downloads", None)
        before, lost = (keeper.begun, len(keeper.lost)) if keeper else (0, 0)
        shown = self.on_file_saved

        def saved(path: Path) -> None:
            self._beside_results(path)
            if shown:
                shown(path)
        self.on_file_saved = saved
        held, self.hold_window = getattr(self, "hold_window", False), True  # the step "end" closes the browser at once; whoever runs the task closes it after this
        try:
            ok, reason = await self._execute_steps(steps, name, **how)
            canceled = lambda: bool(self._cancel_event and self._cancel_event.is_set())  # noqa: E731
            if keeper is None or canceled():
                return ok, reason
            if ok and keeper.begun == before and self._clicked_last(steps):
                until = time.monotonic() + AFTER_CLICK
                while time.monotonic() < until and keeper.begun == before and not canceled():
                    await asyncio.sleep(0.1)
            until = time.monotonic() + (FILE_SECONDS if ok else 5)
            while not await keeper.arrived(0.5) and time.monotonic() < until and not canceled():
                pass
            if ok and len(keeper.lost) > lost:
                return False, "The file was not downloaded: " + ", ".join(keeper.lost[lost:])[:200]
            if ok and not await keeper.arrived(0) and not canceled():
                return False, "The file took too long to download"
            return ok, reason
        finally:
            self.on_file_saved, self.hold_window = shown, held

    @staticmethod
    def _clicked_last(steps: list) -> bool:
        kinds = [str((step or {}).get("action") or "") for step in steps]
        kinds = [kind for kind in kinds if kind not in ("end", "log", "write_file", "sleep", "set_tag", "close_tab")]
        return bool(kinds) and kinds[-1] in ("click", "press")

    async def _action_goto(self, step: Dict) -> StepResult:
        page, files = self.page, []

        def came(download: Any) -> None:  # the driver accepts only an ordinary function
            files.append(download)
        page.on("download", came)
        try:
            return await super()._action_goto(step)
        except Exception as error:
            if "Download is starting" not in str(error):
                raise
            for _ in range(20):
                if files:
                    break
                await asyncio.sleep(0.1)
            if not files:
                return StepResult.next()
            self._file_until = time.monotonic() + FILE_SECONDS + 30
            try:
                problem = await asyncio.wait_for(files[0].failure(), FILE_SECONDS)  # waits for the end
            except asyncio.TimeoutError:
                return StepResult.stop("The file took too long to download")
            return StepResult.stop("The file was not downloaded") if problem else StepResult.next()
        finally:
            page.remove_listener("download", came)
