"""One visible, restartable and checked download for the browsers that arrive at the first launch."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import threading
import time
from contextlib import contextmanager
from typing import Any, BinaryIO, Callable, Dict, List

LOGGER = logging.getLogger(__name__)
ATTEMPTS = 5
CHUNK = 256 * 1024

_guard = threading.Lock()
_active: Dict[str, Dict[str, Any]] = {}
_listeners: List[Callable[[], None]] = []
_engine_locks = {"camoufox": threading.Lock(), "cloakbrowser": threading.Lock()}
NAMES = {"camoufox": "Camoufox", "cloakbrowser": "CloakBrowser"}


def listen(callback: Callable[[], None]) -> None:
    """Call back, from any thread, when something visible changes."""
    _listeners.append(callback)


def state(engine: str = "") -> Dict[str, Any]:
    """What is being downloaded for this engine, or for any; empty when nothing is."""
    with _guard:
        found = _active.get(engine) if engine else next(iter(_active.values()), None)
        return dict(found or {})


def _show(engine: str, **values: Any) -> None:
    with _guard:
        before = _active.get(engine)
        after = {**(before or {"engine": engine, "name": NAMES.get(engine, engine)}), **values}
        if before == after:
            return
        _active[engine] = after
    _tell()


def _tell() -> None:
    for callback in list(_listeners):
        try:
            callback()
        except RuntimeError:  # the window is already gone
            _listeners.remove(callback)


@contextmanager
def preparing(engine: str):
    """Two profiles opened together share one download."""
    with _engine_locks[engine]:
        try:
            yield
        finally:
            with _guard:
                shown = _active.pop(engine, None)
            if shown:
                _tell()


def fetch(engine: str, url: str, output: BinaryIO, sha256: str = "", pause: Callable[[float], None] = time.sleep) -> None:
    """Download into a seekable file, continuing after a broken connection."""
    import httpx

    received = total = failures = 0
    validator = ""
    while True:
        headers = {"Accept-Encoding": "identity"}
        if received and validator:
            headers.update({"Range": f"bytes={received}-", "If-Range": validator})
        progressed = False
        try:
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=httpx.Timeout(20, read=45)) as response:
                if response.status_code in (429, 500, 502, 503, 504):
                    raise httpx.TransportError(f"the server answered {response.status_code}")
                if response.is_error:
                    raise RuntimeError(f"{NAMES[engine]} was not downloaded: the server answered {response.status_code}")
                if response.status_code != 206:
                    received = 0
                    total = int(response.headers.get("Content-Length") or 0)
                    etag = response.headers.get("ETag") or ""
                    validator = "" if etag.startswith("W/") else etag or response.headers.get("Last-Modified") or ""
                output.seek(received)
                output.truncate()
                for chunk in response.iter_bytes(CHUNK):
                    output.write(chunk)
                    received += len(chunk)
                    progressed = True
                    _show(engine, stage="Downloading", percent=min(99, received * 100 // total) if total else 0, megabytes=total // 2**20)
            if total and received != total:
                raise httpx.TransportError("the connection was closed early")
            break
        except httpx.TransportError as error:
            failures = 1 if progressed else failures + 1
            LOGGER.warning("Downloading %s stopped at %d of %d bytes: %s", NAMES[engine], received, total, type(error).__name__)
            if failures >= ATTEMPTS:
                raise RuntimeError(f"{NAMES[engine]} was not downloaded: no connection to {httpx.URL(url).host}. "
                                   "Check the internet connection and open the profile again") from error
            _show(engine, stage="Reconnecting", percent=min(99, received * 100 // total) if total else 0, megabytes=total // 2**20)
            pause(2.0 ** failures)
    output.flush()
    if sha256:
        _show(engine, stage="Checking", percent=100)
        output.seek(0)
        if hashlib.file_digest(output, "sha256").hexdigest() != sha256:
            raise RuntimeError(f"{NAMES[engine]} was not installed: the downloaded file differs from the published one")
    output.seek(0)
    _show(engine, stage="Unpacking", percent=100)


def prepare_cloakbrowser() -> None:
    """Have the CloakBrowser binary ready before the launch, which would otherwise download it silently."""
    try:
        from cloakbrowser import download
    except ImportError:
        return

    def visible(url: str, destination) -> None:
        with open(destination, "wb+") as output:
            fetch("cloakbrowser", url, output)

    with preparing("cloakbrowser"):
        if hasattr(download, "_download_file"):
            download._download_file = visible
        download.ensure_binary()


async def in_background(work: Callable[[], Any]) -> Any:
    """Like asyncio.to_thread, but a cancelled caller does not wait for the thread at exit."""
    loop, future = asyncio.get_running_loop(), asyncio.get_running_loop().create_future()

    def settle(result: Any, error: BaseException | None) -> None:
        if not future.done():
            future.set_exception(error) if error else future.set_result(result)

    def run() -> None:
        try:
            outcome = work(), None
        except Exception as error:
            outcome = None, error
        try:
            loop.call_soon_threadsafe(settle, *outcome)
        except RuntimeError:
            pass  # the caller has left

    threading.Thread(target=run, daemon=True, name="engine-prepare").start()
    return await future
