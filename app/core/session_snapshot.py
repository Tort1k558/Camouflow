"""Tabs and cookies that a browser does not keep across a restart by itself.

Browsers drop session cookies on a normal exit and lose recent writes when they are
killed. The snapshot keeps the open tab addresses and every cookie next to the browser
data of one profile. Cookies are restored only when the browser no longer has them, so
a newer value in the browser always wins over the snapshot.
"""

from __future__ import annotations

import asyncio
import ctypes
import json
import os
import sys
import tempfile
import time
import weakref
from pathlib import Path
from typing import Any, Callable, Optional

from .start_pages import missing

FILE_NAME = "camouflow-session.bin"
SCHEMA = 1
INTERVAL_SECONDS = 15.0
SETTLE_SECONDS = 2.0
LOOK_SECONDS = 1.0  # how old the cookies kept in memory may be; the file is written less often
CLOSE_CONFIRM_SECONDS = 8.0
CAPTURE_TIMEOUT_SECONDS = 4.0
MAX_TABS = 100
MAX_URL = 8192
MAX_FILE_BYTES = 32 * 1024 * 1024
RESTORE_CONCURRENCY = 4
_HEADER = b"CFSESS1"
_COOKIE_FIELDS = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite", "partitionKey")


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(payload: bytes, protect: bool) -> bytes:
    """Encrypt or decrypt for the current Windows user."""
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buffer = ctypes.create_string_buffer(payload, len(payload))
    source, target = _Blob(len(payload), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), _Blob()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise OSError("Windows data protection failed")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel32.LocalFree(target.data)


def restorable(url: object) -> bool:
    return (isinstance(url, str) and url.startswith(("http://", "https://", "file://")) and len(url) <= MAX_URL)


def read_snapshot(directory: Path) -> Optional[dict[str, Any]]:
    """Return a valid snapshot, or None when it is missing, damaged or from another user."""
    path = Path(directory) / FILE_NAME
    try:
        if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
            return None
        raw = path.read_bytes()
        if raw[:len(_HEADER)] != _HEADER:
            return None
        mode, payload = raw[len(_HEADER):len(_HEADER) + 1], raw[len(_HEADER) + 1:]
        if mode == b"D":
            if sys.platform != "win32":
                return None
            payload = _dpapi(payload, False)
        elif mode != b"P":
            return None
        data = json.loads(payload.decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return None
    tabs, cookies = data.get("tabs"), data.get("cookies")
    if not isinstance(tabs, list) or not isinstance(cookies, list):
        return None
    return {"tabs": [url for url in tabs if restorable(url)][:MAX_TABS],
            "cookies": [cookie for cookie in cookies if isinstance(cookie, dict)],
            "apply": data["apply"] if data.get("apply") in ("merge", "replace") else ""}


def write_snapshot(directory: Path, tabs: list[str], cookies: list[dict], apply: str = "") -> None:
    """`apply` marks cookies from a teammate: at the next start they win over the browser's own."""
    payload = json.dumps({"schema": SCHEMA, "saved": int(time.time()), "tabs": tabs, "cookies": cookies, "apply": apply},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data = _HEADER + (b"D" + _dpapi(payload, True) if sys.platform == "win32" else b"P" + payload)
    directory = Path(directory)
    handle, name = tempfile.mkstemp(prefix=FILE_NAME, suffix=".tmp", dir=directory)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, directory / FILE_NAME)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def _cookie_key(cookie: dict) -> tuple:
    return (cookie.get("name"), cookie.get("domain"), cookie.get("path"), str(cookie.get("partitionKey") or ""))


def missing_cookies(saved: list[dict], current: list[dict], now: float) -> list[dict]:
    """Saved, unexpired cookies that the browser does not have any more."""
    present = {_cookie_key(cookie) for cookie in current}
    result = []
    for cookie in saved:
        expires = cookie.get("expires", -1)
        if not isinstance(expires, (int, float)) or (expires != -1 and expires <= now):
            continue
        if not cookie.get("name") or not cookie.get("domain") or _cookie_key(cookie) in present:
            continue
        result.append({key: cookie[key] for key in _COOKIE_FIELDS if cookie.get(key) is not None})
    return result


class SessionKeeper:
    """Restores one browser context from its snapshot and keeps the snapshot current."""

    def __init__(self, directory: Path, logger, restore_tabs: bool) -> None:
        self.directory = Path(directory)
        self.logger = logger
        self.restore_tabs = restore_tabs
        self.start_pages: list[str] = []
        self.opened_tabs = 0
        self._context = None
        self._saved_tabs: list[str] = []
        self._written: Optional[tuple] = None
        self._latest: Optional[tuple] = None  # seen last; written at the end even when the browser does not answer any more
        self._last_close = float("-inf")
        self._intended: "weakref.WeakKeyDictionary[Any, str]" = weakref.WeakKeyDictionary()
        self._tasks: set[asyncio.Task] = set()
        self._dirty: Optional[asyncio.Event] = None
        self._save_lock: Optional[asyncio.Lock] = None

    async def restore_cookies(self, context) -> int:
        snapshot = await asyncio.to_thread(read_snapshot, self.directory)
        if snapshot is None:
            return 0
        self._saved_tabs = snapshot["tabs"]
        if snapshot["apply"] == "replace":
            await context.clear_cookies()
        present = [] if snapshot["apply"] else await context.cookies()
        cookies = missing_cookies(snapshot["cookies"], present, time.time())
        if not cookies:
            return 0
        try:
            await context.add_cookies(cookies)
            return len(cookies)
        except Exception:
            restored = 0
            for cookie in cookies:  # one unusual cookie must not discard the rest
                try:
                    await context.add_cookies([cookie])
                    restored += 1
                except Exception:
                    continue
            self.logger.warning("Restored %s of %s saved cookies", restored, len(cookies))
            return restored

    async def start(self, context, first_page) -> None:
        """Begin keeping the snapshot; reopen saved tabs in the background when requested."""
        self._context = context
        self._dirty, self._save_lock = asyncio.Event(), asyncio.Lock()
        tabs = list(self._saved_tabs) if self.restore_tabs else []
        tabs += missing(self.start_pages, tabs)
        pages = []
        for index, url in enumerate(tabs):
            page = first_page if index == 0 else await context.new_page()
            self._intended[page] = url
            pages.append((page, url))
        self.opened_tabs = len(pages)
        context.on("page", self._watch_last)
        for page in list(context.pages):
            self._watch_last(page)
        if self.restore_tabs:
            context.on("page", self._watch_page)
            for page in list(context.pages):
                self._watch_page(page)
        if pages:
            self._spawn(self._open_tabs(pages))
            try:
                await first_page.bring_to_front()
            except Exception:
                pass
        self._spawn(self._run())
        self._spawn(self._look())

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _open_tabs(self, pages) -> None:
        gate = asyncio.Semaphore(RESTORE_CONCURRENCY)

        async def open_one(page, url):
            async with gate:
                try:
                    if page.url in ("", "about:blank"):  # the user may already have used the tab
                        await page.goto(url, wait_until="commit", timeout=45000)
                except Exception as exc:
                    self.logger.warning("A saved tab did not load: %s", type(exc).__name__)

        await asyncio.gather(*(open_one(page, url) for page, url in pages))

    def _watch_last(self, page) -> None:
        """A window closed by its cross gives no time: the browser still answers for a moment after its last tab."""
        page.on("close", lambda *_args: self._spawn(self._capture_quietly()) if self._context is not None and not self._context.pages else None)

    async def _look(self) -> None:
        while True:
            await asyncio.sleep(LOOK_SECONDS)
            await self._capture_quietly()

    async def _capture_quietly(self) -> None:
        try:
            await self._capture()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.logger.debug("Cookies were not read: %s", type(exc).__name__)

    async def _capture(self) -> tuple:
        context = self._context
        tabs = self._tabs()
        cookies = await asyncio.wait_for(context.cookies(), timeout=CAPTURE_TIMEOUT_SECONDS)
        if not context.pages and self._latest is not None:
            # With its last tab the browser has already forgotten the cookies that live until it is closed.
            present = {_cookie_key(cookie) for cookie in cookies}
            cookies = cookies + [cookie for cookie in self._latest[1] if cookie.get("expires", -1) == -1 and _cookie_key(cookie) not in present]
        self._latest, self._saved_tabs = (tabs, cookies), tabs
        return self._latest

    def _watch_page(self, page) -> None:
        page.on("framenavigated", lambda frame: self._navigated(page, frame))
        page.on("close", lambda *_args: self._closed())

    def _navigated(self, page, frame) -> None:
        if getattr(frame, "parent_frame", None) is None:
            if restorable(page.url):
                self._intended.pop(page, None)
            self._mark()

    def _closed(self) -> None:
        self._last_close = time.monotonic()
        self._mark()

    def _mark(self) -> None:
        if self._dirty is not None:
            self._dirty.set()

    async def _run(self) -> None:
        while True:
            try:
                await asyncio.wait_for(self._dirty.wait(), timeout=INTERVAL_SECONDS)
                self._dirty.clear()
                await asyncio.sleep(SETTLE_SECONDS)
            except asyncio.TimeoutError:
                pass
            await self.save()

    def _tabs(self) -> list[str]:
        if not self.restore_tabs:
            return self._saved_tabs
        tabs = []
        for page in self._context.pages:
            url = page.url if restorable(page.url) else self._intended.get(page, "")
            if restorable(url):
                tabs.append(url)
        # A window closes its tabs one by one, sometimes over seconds. Fewer tabs right after
        # a close may be that, so keep the previous list until the browser has stayed open.
        if len(tabs) < len(self._saved_tabs) and time.monotonic() - self._last_close < CLOSE_CONFIRM_SECONDS:
            return self._saved_tabs
        # An empty list means a closed window or only blank tabs: keep the previous tabs.
        return tabs[:MAX_TABS] or self._saved_tabs

    async def save(self) -> bool:
        """Write the snapshot when it changed. Never raises for a browser that is going away."""
        context = self._context
        if context is None:
            return False
        try:
            async with self._save_lock:
                try:
                    state = await self._capture()
                except Exception as exc:
                    self.logger.debug("Session snapshot of a moment ago is used: %s", type(exc).__name__)
                    state = self._latest
                    if state is None or state == self._written:
                        return False
                if state == self._written:
                    return True
                await asyncio.to_thread(write_snapshot, self.directory, *state)
                self._written = state
                return True
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.logger.debug("Session snapshot skipped: %s", type(exc).__name__)
            return False

    async def finish(self) -> None:
        """Take the last snapshot and stop background work."""
        if self._context is None:
            return
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self.save()
        self._context = None


def import_needed(directory: Path, payload: Callable[[], bytes]) -> Optional[str]:
    """Return the digest of a storage-state file that this profile has not imported yet."""
    import hashlib

    digest = hashlib.sha256(payload()).hexdigest()
    try:
        done = (Path(directory) / "camouflow-state-import.txt").read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        done = ""
    return None if done == digest else digest


def mark_imported(directory: Path, digest: str) -> None:
    (Path(directory) / "camouflow-state-import.txt").write_text(digest + "\n", encoding="ascii")
