"""One-click installation of the Glint browser published with this application.

The address, size and SHA-256 of the package are part of the application, so a changed download
is refused. The verified store in native/distribution.py keeps versions side by side; this module
only downloads the package and picks the installed browser at launch.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

from app.storage.db import DATA_ROOT

CHUNK = 1024 * 1024
ATTEMPTS = 6  # breaks in a row, about a minute
_pause = time.sleep
NOT_INSTALLED = "Glint is not installed. Open Browser engines, choose Glint and press Install."
ALREADY = "Glint is already being installed"
WRONG_FILE = "This is not the Glint file of this version. Download it with the button here"
_LOCK = threading.Lock()
UNREACHABLE = threading.Event()  # this network does not give the package
CLOSING = threading.Event()  # the program is closing: what has come stays for the next start
MOVE_SECONDS = 90.0


@dataclass(frozen=True)
class GlintRelease:
    version: str  # Chromium version, shown to people
    url: str
    sha256: str
    size: int


# Set together with the published package. None means this build of the app offers no download.
RELEASE: Optional[GlintRelease] = GlintRelease(
    "159.0.8154.113",
    "https://github.com/Tort1k558/Camouflow/releases/download/glint-159.0.8154.113-r6/glint-159.0.8154.113-r6-windows-x64.tar.gz",
    "4e7bab84134d7b2dcc728ec656e1dc6e50eae0f47b8b33b834a92dd8f364c9d1",
    195729562,
)


class Cancelled(RuntimeError):
    pass


def store_directory() -> Path:
    return (Path(DATA_ROOT) / "engines" / "glint").resolve()


def installed() -> Optional[dict]:
    """The active installed browser, without hashing it again: every file was checked at installation."""
    root = store_directory()
    try:
        digest = json.loads((root / "current.json").read_text(encoding="utf-8"))["active"]
        if not isinstance(digest, str) or len(digest) != 64 or not digest.isalnum():
            return None
        release = root / "releases" / digest
        metadata = json.loads((release / "native-release.json").read_text(encoding="utf-8"))
        executable = (release / metadata["executable"]).resolve()
        if not executable.is_relative_to(release) or not executable.is_file():
            return None
        return {"version": str(metadata["chromium_version"]), "sha256": digest, "executable": executable}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def supports_whole_device(executable: Path) -> bool:
    """Glint 1.1 and later can report another graphics card and keeps the screen right at any scale."""
    return _build(executable) >= (1, 1)


def supports_chrome_name(executable: Path) -> bool:
    """Glint 1.2 and later can introduce itself as ordinary Chrome does."""
    return _build(executable) >= (1, 2)


def supports_hidden_maximized(executable: Path) -> bool:
    """Glint 1.3 and later draw no frame around a hidden maximized window, as there is none in a visible one."""
    return _build(executable) >= (1, 3)


def supports_windows_fonts(executable: Path) -> bool:
    """Glint 1.4 and later can hide the fonts that did not come with Windows."""
    return _build(executable) >= (1, 4)


def _build(executable: Path) -> tuple[int, ...]:
    try:
        metadata = json.loads((Path(executable).parent / "native-release.json").read_text(encoding="utf-8"))
        return tuple(int(part) for part in str(metadata["native_version"]).split(".")[:2])
    except (OSError, ValueError, KeyError, TypeError):
        return ()


def update_available() -> bool:
    current = installed()
    return RELEASE is not None and current is not None and current["sha256"] != RELEASE.sha256


def resolve_executable(settings: dict) -> Path:
    """A browser chosen by hand wins; otherwise use the installed one."""
    from .native.distribution import resolve_native_executable

    source = settings.get("binary_source", "explicit")
    chosen = settings.get("binary_store" if source == "managed" else "executable_path")
    try:
        return resolve_native_executable(settings)
    except ValueError as error:
        if source not in ("explicit", "managed") or chosen not in ("", None):
            raise
        current = installed()
        if current is not None:
            return current["executable"]
        if source == "managed":
            raise
        raise ValueError(NOT_INSTALLED) from error


def _download(release: GlintRelease, target: Path, progress: Callable[[int, int], None], cancelled: Callable[[], bool]) -> None:
    """Continues the part that is already in `target`: 200 MB from the beginning after every break never ended on a weak line."""
    import httpx

    address = urlsplit(release.url)
    if address.scheme != "https" and address.hostname != "127.0.0.1":
        raise ValueError("The Glint package must be downloaded over HTTPS")
    received = target.stat().st_size if target.exists() else 0
    headers = {"Accept-Encoding": "identity", **({"Range": f"bytes={received}-"} if 0 < received < release.size else {})}
    if received != release.size:
        with httpx.stream("GET", release.url, headers=headers, follow_redirects=True, timeout=httpx.Timeout(30, read=60)) as response:
            response.raise_for_status()
            if response.status_code != 206 or not response.headers.get("Content-Range", "").startswith(f"bytes {received}-"):
                received = 0
            offered = response.headers.get("Content-Range", "").rpartition("/")[2] if received else response.headers.get("Content-Length", "")
            if offered.isdigit() and int(offered) != release.size:
                raise ValueError("The downloaded package differs from the published one")
            with target.open("r+b" if target.exists() else "wb") as output:
                output.seek(received)
                output.truncate()
                for chunk in response.iter_bytes(CHUNK):
                    if cancelled():
                        raise Cancelled("Installation cancelled")
                    received += len(chunk)
                    if received > release.size:
                        raise ValueError("The downloaded package is larger than published")
                    output.write(chunk)
                    progress(received, release.size)
        if received < release.size:
            raise httpx.RemoteProtocolError("The connection was closed early")
    with target.open("rb") as package:
        if hashlib.file_digest(package, "sha256").hexdigest() != release.sha256:
            raise ValueError("The downloaded package differs from the published one")


def _download_patiently(release: GlintRelease, target: Path, progress: Callable[[int, int], None], stage: Callable[[str], None], cancelled: Callable[[], bool]) -> None:
    """Gives up after several breaks in a row without anything new, not after several breaks."""
    import httpx

    most = failures = 0
    while True:
        try:
            stage("Reconnecting" if failures else "Downloading")
            _download(release, target, progress, cancelled)
            return
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            have = target.stat().st_size if target.exists() else 0
            failures = 1 if have > most else failures + 1
            most = max(most, have)
            if failures >= ATTEMPTS:
                UNREACHABLE.set()
                raise OSError(f"Cannot download Glint: {type(error).__name__}") from error
        for _ in range(2 ** failures * 4):
            if cancelled():
                raise Cancelled("Installation cancelled")
            _pause(0.25)


def _wait_until_movable(folder: Path, seconds: float = MOVE_SECONDS) -> None:
    """An antivirus opens fresh files to scan them, and Windows then refuses to move their folder."""
    probe = folder.with_name(folder.name + "-probe")
    end = time.monotonic() + seconds
    while True:
        try:
            folder.rename(probe)
            break
        except PermissionError:
            if time.monotonic() >= end:
                raise OSError("Windows does not let CamouFlow move the unpacked browser. An antivirus may be checking it: "
                              "wait a minute and press Install again") from None
            time.sleep(0.5)
    for attempt in range(20):
        try:
            probe.rename(folder)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def _patient_store(base, root: Path):
    class Store(base):
        def _inspect_directory(self, release: Path, digest: str) -> dict:
            metadata = super()._inspect_directory(release, digest)
            if release.name == "payload":  # verified and about to be moved into place
                _wait_until_movable(release)
            return metadata

    return Store(root)


def _remove_unused(root: Path) -> None:
    """Keep the active and the previous version; a browser in use cannot be deleted and stays for next time."""
    try:
        current = json.loads((root / "current.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    keep = {current.get("active"), current.get("previous")}
    for path in (root / "releases").iterdir():
        if path.name not in keep and path.is_dir() and not path.is_symlink() and not path.is_junction():
            shutil.rmtree(path, ignore_errors=True)


def _forget_unfinished(root: Path, package: Path) -> None:
    """What a program that was closed in the middle has left: up to a gigabyte. Only one program works in this folder."""
    for path in root.parent.glob("glint-download-*"):
        if path != package and path.is_file():
            path.unlink(missing_ok=True)
    for path in root.glob("native-install-*"):
        if path.is_dir() and not path.is_symlink() and not path.is_junction():
            shutil.rmtree(path, ignore_errors=True)


def install(progress: Callable[[int, int], None] = lambda done, total: None, stage: Callable[[str], None] = lambda text: None,
            cancelled: Callable[[], bool] = lambda: False, release: Optional[GlintRelease] = None, source: Optional[Path] = None) -> dict:
    """Download, verify, try to start and activate the published browser. `source`: a person has downloaded the package."""
    from .native.distribution import NativeBinaryStore

    release = release or RELEASE
    if release is None:
        raise ValueError("This version of CamouFlow has no Glint package yet")
    if not _LOCK.acquire(blocking=False):
        raise ValueError(ALREADY)
    try:
        root = store_directory()
        root.parent.mkdir(parents=True, exist_ok=True)
        # The package, its verified copy and the unpacked browser exist together for a moment.
        needed = release.size * 5
        if shutil.disk_usage(root.parent).free < needed:
            raise OSError(f"Not enough disk space: {needed / 2**30:.1f} GB is needed during installation")
        # The name stays the same: what has come before the program was closed is not downloaded again.
        package = root.parent / f"glint-download-{release.sha256[:16]}.part"
        if source is not None:  # looked at before anything here is touched
            stage("Checking and unpacking")
            if source.stat().st_size != release.size:
                raise ValueError(WRONG_FILE)
            with source.open("rb") as chosen:
                if hashlib.file_digest(chosen, "sha256").hexdigest() != release.sha256:
                    raise ValueError(WRONG_FILE)
        _forget_unfinished(root, package)
        try:
            if source is None:
                _download_patiently(release, package, progress, stage, cancelled)
            else:
                shutil.copyfile(source, package)
            stage("Checking and unpacking")
            store = _patient_store(NativeBinaryStore, root)
            metadata = store.install_archive(package, release.sha256)
        except (ValueError, Cancelled) as error:  # not the published file, or the person does not want it
            if not (isinstance(error, Cancelled) and CLOSING.is_set()):
                package.unlink(missing_ok=True)
            raise
        UNREACHABLE.clear()  # it is here
        package.unlink(missing_ok=True)
        if cancelled():
            raise Cancelled("Installation cancelled")
        stage("Starting for the first time")
        asyncio.run(store.activate(metadata["release_sha256"]))
        _remove_unused(root)
        return installed() or {}
    finally:
        _LOCK.release()
