"""A VPN program that has closed or crashed can leave its proxy in Windows. Then the program would reach neither updates nor the market.

Only a proxy on this very computer is looked at: nobody answers there, so there is nothing to go through. Profiles are not concerned.
"""

from __future__ import annotations

import logging
import os
import socket
from urllib.parse import urlsplit
from urllib.request import getproxies, install_opener

try:
    from urllib.request import getproxies_registry
except ImportError:  # not Windows
    getproxies_registry = getproxies

LOGGER = logging.getLogger(__name__)
_LOCAL = ("127.0.0.1", "localhost", "::1")
_ours = False  # NO_PROXY was set here
_through = ""  # HTTP_PROXY and HTTPS_PROXY were set here to this address
_last = None  # what Windows said at the previous look


def _answers(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def set_in_windows() -> bool:
    """Is there a proxy in the settings of Windows, as VPN programs write it? Its own address or a script that tells it."""
    if getproxies_registry():
        return True
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            return bool(str(winreg.QueryValueEx(key, "AutoConfigURL")[0]).strip())
    except (ImportError, OSError):
        return False


def _speaks_http(host: str, port: int) -> bool:
    """VPN programs of today take HTTP and SOCKS at one address, although they may write only SOCKS into Windows."""
    try:
        with socket.create_connection((host, port), timeout=1.0) as line:
            line.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())  # itself: somebody listens there
            return line.recv(5) == b"HTTP/"
    except OSError:
        return False


def _set(everything_directly: bool, through: str) -> None:
    global _ours, _through
    if everything_directly:
        os.environ["NO_PROXY"] = "*"
    elif _ours:
        os.environ.pop("NO_PROXY", None)
    for name in ("HTTP_PROXY", "HTTPS_PROXY"):
        if through:
            os.environ[name] = through
        elif _through:
            os.environ.pop(name, None)
    _ours, _through = everything_directly, through


def step_around() -> bool:
    """Look at the proxy of Windows again, which a VPN program may have changed. True when the program goes directly.

    A dead one is stepped around. One written as SOCKS is used as HTTP when it understands that: our connections cannot do
    SOCKS and would fail before they start.
    """
    global _last
    if not _ours and (os.environ.get("NO_PROXY") or os.environ.get("no_proxy")):
        return False  # the person has decided
    found = getproxies_registry() if _ours or _through else getproxies()  # with our own marks the latter tells only them
    if found != _last:
        install_opener(None)  # urllib remembers the proxy of its first request for ever
        _last = dict(found)
    places, socks = set(), set()
    for kind, value in found.items():
        if kind in ("http", "https", "all", "socks"):
            try:
                parts = urlsplit(value if "://" in value else "http://" + value)
                place = (parts.hostname or "", parts.port or (1080 if parts.scheme.startswith("socks") else 80))
            except ValueError:
                continue
            places.add(place)
            if kind != "socks" and parts.scheme.startswith("socks"):
                socks.add(place)
    if places and all(host in _LOCAL and not _answers(host, port) for host, port in places):
        if not _ours:
            LOGGER.warning("The proxy set in Windows does not answer, so the program connects directly")
        _set(True, "")
        return True
    if socks:
        host, port = sorted(socks)[0]
        if _speaks_http(host, port):
            _set(False, f"http://{f'[{host}]' if ':' in host else host}:{port}")
            return False
        if not _ours:
            LOGGER.warning("The proxy set in Windows is only SOCKS, so the program connects directly")
        _set(True, "")
        return True
    _set(False, "")
    return False
