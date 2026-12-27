"""Ask Windows not to fall asleep by itself while tasks repeat. The screen may go dark as usual.

Closing the lid, the Sleep button and an empty battery work as before. The request lives as long as the thread that
made it: when the program is closed or dies, Windows forgets it.
"""

from __future__ import annotations

import ctypes
import sys

CONTINUOUS, SYSTEM_REQUIRED = 0x80000000, 0x00000001


def ask(awake: bool) -> bool:
    if sys.platform != "win32":
        return False
    call = ctypes.windll.kernel32.SetThreadExecutionState
    call.argtypes, call.restype = [ctypes.c_uint32], ctypes.c_uint32
    return bool(call(CONTINUOUS | (SYSTEM_REQUIRED if awake else 0)))
