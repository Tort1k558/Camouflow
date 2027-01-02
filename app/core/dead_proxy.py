"""A VPN program that has closed or crashed can leave its proxy in Windows. Then the program would reach neither updates nor the market.

Only a proxy on this very computer is looked at: nobody answers there, so there is nothing to go through. Profiles are not concerned.
"""

from __future__ import annotations

import logging
import os
import socket
from urllib.parse import urlsplit
from urllib.request import getproxies

LOGGER = logging.getLogger(__name__)
_LOCAL = ("127.0.0.1", "localhost", "::1")
_ours = False  # NO_PROXY was set here


def _answers(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def step_around() -> bool:
    """Go directly while the proxy of the computer is dead, and through it again when it answers. True when going directly."""
    global _ours
    if _ours:
        os.environ.pop("NO_PROXY", None)
        _ours = False
    elif os.environ.get("NO_PROXY") or os.environ.get("no_proxy"):
        return False  # the person has decided
    places = set()
    for kind, value in getproxies().items():
        if kind in ("http", "https", "all", "socks"):
            try:
                parts = urlsplit(value if "://" in value else "http://" + value)
                places.add((parts.hostname or "", parts.port or 80))
            except ValueError:
                continue
    if not places or any(host not in _LOCAL or _answers(host, port) for host, port in places):
        return False
    os.environ["NO_PROXY"] = "*"
    _ours = True
    LOGGER.warning("The proxy set in Windows does not answer, so the program connects directly")
    return True
