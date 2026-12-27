import asyncio
import time
from typing import Any, Dict

from .base import StepResult

FILE_SECONDS = 600.0  # as long as a large file may take


class FileSteps:
    """An address that is a file: the browser downloads it and the page stays as it was."""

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
