"""An unexpected error in one button must not close the whole program.

PyQt ends the process at once when a handler raises and nobody has asked to hear about it: the window disappeared
without a word, and with it every open profile and running task. Here the error goes to the log and the person is told.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Any, Callable, Dict

from app.start_trouble import kind_of

LOGGER = logging.getLogger(__name__)
TOLD = "Something unexpected has happened, and this action may not be finished. CamouFlow goes on. If it happens again, open Activity log, press Save diagnostics and send us the file"
KNOWN = {
    "full": "Not saved: there is no free space on the disk. Free some space and do it again. CamouFlow goes on",
    "forbidden": "Not done: Windows does not let CamouFlow change its file. Most often it is the antivirus or Controlled folder access in Windows Security: allow CamouFlow there and do it again",
}
QUIET = 60  # seconds between two messages: a timer could fail every moment
QUIET_KNOWN = 3  # the person presses again after making space and must hear the answer


class Survivor:
    def __init__(self, tell: Callable[[str], None]) -> None:
        self._tell, self._seen, self._told = tell, {}, 0.0  # type: Any, Dict[str, int], float
        self._lock = threading.Lock()

    def __call__(self, kind: type, error: BaseException, trace: Any) -> None:
        if not issubclass(kind, Exception):  # Ctrl+C and the end of the program
            sys.__excepthook__(kind, error, trace)
            return
        try:
            last = trace
            while last is not None and last.tb_next is not None:
                last = last.tb_next
            place = f"{kind.__name__} {last.tb_frame.f_code.co_filename}:{last.tb_lineno}" if last is not None else kind.__name__
            text = KNOWN.get(kind_of(error), TOLD)
            now = time.monotonic()
            with self._lock:
                count = self._seen[place] = self._seen.get(place, 0) + 1
                tell = not self._told or now - self._told > (QUIET if text is TOLD else QUIET_KNOWN)
                if tell:
                    self._told = now
            if count <= 3 or count % 1000 == 0:
                LOGGER.error("Unexpected error, time %s", count, exc_info=(kind, error, trace))
            if tell:
                self._tell(text)
        except Exception:  # never a reason to end after all
            pass


def install(tell: Callable[[str], None]) -> Survivor:
    survivor = Survivor(tell)
    sys.excepthook = survivor
    threading.excepthook = lambda given: None if given.exc_type is SystemExit else LOGGER.error(
        "Unexpected error in the background", exc_info=(given.exc_type, given.exc_value or given.exc_type(), given.exc_traceback))
    return survivor
