"""Has this computer lost its connection? Then a site that does not open is not news, and a repeating task waits.

No known address answers, and either Windows sees no internet or these addresses did answer before: behind a router that
has lost its line Windows notices nothing for minutes. A network where they are always closed goes on working as before.
"""

from __future__ import annotations

import ctypes
import ipaddress
import socket
import sys
import threading
import time
from urllib.parse import urlsplit

KNOWN = (("1.1.1.1", 443), ("8.8.8.8", 443), ("77.88.8.8", 443), ("9.9.9.9", 443))
KEPT = 20.0


class _Hint(ctypes.Structure):
    _fields_ = [("level", ctypes.c_int), ("cost", ctypes.c_int), ("a", ctypes.c_ubyte), ("b", ctypes.c_ubyte), ("c", ctypes.c_ubyte)]


def windows_sees_none() -> bool:
    """Immediate. False when Windows cannot tell."""
    if sys.platform != "win32":
        return False
    try:
        hint = _Hint()
        return ctypes.windll.iphlpapi.GetNetworkConnectivityHint(ctypes.byref(hint)) == 0 and hint.level in (1, 2)  # none, only the local network
    except (AttributeError, OSError):  # Windows 10 before 2004
        return False


def nobody_answers() -> bool:
    for address in KNOWN:
        try:
            socket.create_connection(address, timeout=1.5).close()
            return False
        except OSError:
            continue
    return True


_answered = threading.Event()  # at least once since the program was started
_silent = threading.Event()  # and does not now


def lost() -> bool:
    """Takes up to six seconds: not for the window."""
    if not nobody_answers():
        _answered.set()
        _silent.clear()
        return False
    gone = windows_sees_none() or _answered.is_set()
    (_silent.set if gone else _silent.clear)()
    return gone


def is_near(inputs: dict, steps: list = ()) -> bool:
    """A site on this computer or in the local network does not need the internet."""
    fixed = [step.get("url") or step.get("value") for step in steps or [] if isinstance(step, dict) and step.get("action") in ("goto", "new_tab")]
    for value in [*(inputs or {}).values(), *fixed]:
        try:
            host = (urlsplit(str(value)).hostname or "") if "://" in str(value) else ""
        except ValueError:
            continue
        if not host:
            continue
        try:
            if ipaddress.ip_address(host).is_private:
                return True
        except ValueError:
            if host == "localhost" or "." not in host or host.endswith((".local", ".lan", ".internal")):
                return True
    return False


def settings_for(address: str) -> dict:
    """For httpx: a model on this computer or a modem in the local network is not asked through the VPN set in Windows."""
    return {"trust_env": False} if is_near({"": address}) else {}


class Watch:
    """For the window: answers at once and asks in the background."""

    def __init__(self) -> None:
        self._lost, self._asked, self._busy = False, 0.0, False

    def lost(self) -> bool:
        if not windows_sees_none() and not _silent.is_set():
            self._lost, self._asked = False, 0.0
            return False
        if not self._busy and time.monotonic() - self._asked > KEPT:
            self._busy = True
            threading.Thread(target=self._ask, daemon=True, name="internet").start()
        return self._lost or self._asked == 0.0  # not known yet: a task can wait for some seconds

    def _ask(self) -> None:
        try:
            self._lost = lost()
        finally:
            self._asked, self._busy = time.monotonic(), False
