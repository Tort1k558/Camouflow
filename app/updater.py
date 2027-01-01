"""Updating the packaged Windows application in place.

Profiles, settings and results live next to CamouFlow.exe, so an update replaces exactly two
things, the program file and its _internal folder, and never touches anything else. The new
version is downloaded, compared with the published checksum, started once for a check, and then
does the replacement itself after the old one has closed. Any failure puts the old files back.

This module must not import application storage: the new version runs it from a temporary folder.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass, replace as changed
from pathlib import Path
from typing import Callable, Optional

REPOSITORY = "Tort1k558/Camouflow"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RECENT = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=50"
SPARE = "https://camouflow.site/assets/latest.json"  # the same description on our own site, for networks where GitHub does not open
RUSSIAN = "<!-- ru -->"
PROGRAM = "CamouFlow.exe"
PARTS = ("_internal", PROGRAM)
FOLDER = "updates"
MAX_PACKAGE = 1024 * 1024 * 1024
MAX_UNPACKED = 3 * 1024 * 1024 * 1024


class UpdateError(ValueError):
    """What to tell the user."""


@dataclass(frozen=True)
class Release:
    version: str
    title: str
    notes: str
    page: str
    url: str
    sha256: str
    size: int
    notes_ru: str = ""


def version_key(text: str) -> tuple[int, ...]:
    match = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", str(text or "").strip())
    if not match:
        raise UpdateError("Unknown version format")
    return tuple(map(int, match.groups()))


def russian(body: object) -> str:
    """The Russian part of a description; it stands after the checksums, where older versions do not look."""
    text = str(body or "").replace("\r\n", "\n")
    return text.split(RUSSIAN, 1)[1].strip() if RUSSIAN in text else ""


def parse_release(data: dict) -> Release:
    version = ".".join(map(str, version_key(data.get("tag_name", ""))))
    name = f"CamouFlow-v{version}-windows.zip"
    asset = next((item for item in data.get("assets") or [] if item.get("name") == name), None)
    base = f"https://github.com/{REPOSITORY}/releases/"
    page = str(data.get("html_url") or "")
    if asset is None or not page.startswith(base):
        raise UpdateError("The latest release has no Windows package")
    digest, url, size = str(asset.get("digest") or ""), str(asset.get("browser_download_url") or ""), asset.get("size")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest) or not url.startswith(base + "download/") or not isinstance(size, int) or not 0 < size <= MAX_PACKAGE:
        raise UpdateError("The latest release is not described correctly")
    return Release(version, str(data.get("name") or f"CamouFlow {version}")[:200], str(data.get("body") or "")[:20000], page, url, digest[7:], size, russian(data.get("body"))[:20000])


def latest_release() -> Release:
    import httpx

    try:
        response = httpx.get(LATEST, headers={"Accept": "application/vnd.github+json"}, timeout=20, follow_redirects=True)
        response.raise_for_status()
        return parse_release(response.json())
    except httpx.HTTPError as error:
        # GitHub answers sixty questions an hour from one address, and behind a shared VPN others have asked them.
        for other in (_described_by_pages, _described_by_site):
            try:
                return parse_release(other())
            except (httpx.HTTPError, UpdateError, ValueError, AttributeError):
                continue
        raise UpdateError(f"GitHub cannot be reached: {type(error).__name__}") from error


def _described_by_site() -> dict:
    import httpx

    return httpx.get(SPARE, timeout=20).raise_for_status().json()


def _described_by_pages() -> dict:
    """The same description without the API, from the ordinary pages of the release. It is checked in the same way."""
    import httpx

    base = f"https://github.com/{REPOSITORY}/releases/"
    with httpx.Client(timeout=20) as client:
        page = str(client.get(base + "latest").headers.get("location") or "")
        if not page.startswith(base + "tag/v"):
            raise UpdateError("The latest release is not described correctly")
        version = ".".join(map(str, version_key(page.rsplit("/", 1)[1])))
        name = f"CamouFlow-v{version}-windows.zip"
        url = f"{base}download/v{version}/{name}"
        digest = client.get(url + ".sha256", follow_redirects=True).raise_for_status().text.split()
        size = client.head(url, follow_redirects=True).raise_for_status().headers.get("content-length", "")
    if len(digest) != 2 or digest[1] != name:
        raise UpdateError("The latest release is not described correctly")
    told = next((item["body"] for item in _changes(version) if item["tag_name"] == f"v{version}"), "")
    return {"tag_name": f"v{version}", "name": f"CamouFlow {version}", "body": told, "html_url": page,
            "assets": [{"name": name, "digest": f"sha256:{digest[0].lower()}", "browser_download_url": url, "size": int(size) if size.isdecimal() else 0}]}


def _changes(version: str) -> list[dict]:
    """Every version told in the lists of changes, in the form of the API. Nothing when they cannot be read: the update matters more."""
    import httpx

    parts: dict[str, dict[str, str]] = {}
    for place, language in (("CHANGELOG.md", "en"), ("docs/CHANGELOG.ru.md", "ru")):
        try:
            text = httpx.get(f"https://raw.githubusercontent.com/{REPOSITORY}/v{version}/{place}", timeout=20).raise_for_status().text
        except httpx.HTTPError:
            continue
        for match in re.finditer(r"^## (\d+\.\d+\.\d+)[^\n]*\n(.*?)(?=^## |\Z)", text.replace("\r\n", "\n"), re.M | re.S):
            parts.setdefault(match[1], {})[language] = match[2].strip()
    return [{"tag_name": f"v{key}", "body": told.get("en", "") + (f"\n\n{RUSSIAN}\n\n{told['ru']}" if told.get("ru") else "")} for key, told in parts.items()]


def skipped_notes(release: Release, current: str, data: object, in_russian: bool = False) -> str:
    """The changes of every version after `current`, the newest first; nothing when it is the only one.

    A version without a Russian description is told in English: better so than not at all.
    """
    parts = {}
    for item in data if isinstance(data, list) else []:
        try:
            key = version_key(item["tag_name"])
        except (UpdateError, KeyError, TypeError):
            continue  # releases of Glint have names of their own
        if version_key(current) < key <= version_key(release.version) and not item.get("draft") and not item.get("prerelease"):
            english = str(item.get("body") or "").replace("\r\n", "\n").split("\nVerification:")[0].split(RUSSIAN)[0].strip()
            parts[key] = in_russian and russian(item.get("body")) or english
    if len(parts) < 2:
        return ""
    text = "\n\n".join(f"### {'.'.join(map(str, key))}\n\n{parts[key]}" for key in sorted(parts, reverse=True))
    return text if len(text) <= 40000 else text[:40000].rsplit("\n\n### ", 1)[0]


def with_skipped(release: Release, current: str) -> Release:
    """A person who has skipped versions learns what they brought, too. Without an answer the notes stay as they are."""
    import httpx

    try:
        response = httpx.get(RECENT, headers={"Accept": "application/vnd.github+json"}, timeout=20, follow_redirects=True)
        data = response.json() if response.is_success else _changes(release.version)
        notes, notes_ru = skipped_notes(release, current, data), skipped_notes(release, current, data, True)
    except (httpx.HTTPError, ValueError):
        return release
    return changed(release, notes=notes, notes_ru=notes_ru) if notes else release


def installation() -> Optional[Path]:
    """Folder of the packaged application, or None when it cannot update itself."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return None
    folder = Path(sys.executable).resolve().parent
    return folder if (folder / PROGRAM).is_file() and (folder / "_internal").is_dir() else None


def _unpack(package: Path, target: Path) -> None:
    with zipfile.ZipFile(package) as archive:
        members = archive.infolist()
        if sum(item.file_size for item in members) > MAX_UNPACKED:
            raise UpdateError("The update is unexpectedly large")
        root = target.resolve()
        for item in members:
            path = (target / item.filename).resolve()
            parts = Path(item.filename).parts
            if not path.is_relative_to(root) or not parts or parts[0] != "CamouFlow" or (len(parts) > 1 and parts[1] not in PARTS):
                raise UpdateError("The update contains unexpected files")
            if len(str(path)) > 255:
                raise UpdateError("The path to the program folder is too long. Move it closer to the root of the disk, for example C:\\CamouFlow")
        archive.extractall(target)
    if any(not (target / "CamouFlow" / part).exists() for part in PARTS):
        raise UpdateError("The update is incomplete")


def _report_version(program: Path, folder: Path) -> str:
    """Start the new version once: it writes its version and exits."""
    report = folder / "version.json"
    try:
        subprocess.run([str(program), "--report-version", str(report)], timeout=120, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return str(json.loads(report.read_text(encoding="utf-8"))["version"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        raise UpdateError("The new version does not start on this computer; the current one is kept") from error


def prepare(release: Release, folder: Path, current: str, progress: Callable[[int, int], None] = lambda done, total: None,
            stage: Callable[[str], None] = lambda text: None, cancelled: Callable[[], bool] = lambda: False, source: Optional[Path] = None) -> Path:
    """Download and check a release. Returns the new program, ready to replace the one in the folder.

    `source`: a person has downloaded the package. It must be the published one, byte for byte.
    """
    import httpx

    if version_key(release.version) <= version_key(current):
        raise UpdateError("This version is already installed")
    if source is not None:
        stage("Checking")
        try:
            with source.open("rb") as chosen:
                right = source.stat().st_size == release.size and hashlib.file_digest(chosen, "sha256").hexdigest() == release.sha256
        except OSError as error:
            raise UpdateError("The chosen file cannot be read") from error
        if not right:
            raise UpdateError(f"This is not the file of CamouFlow {release.version}. Download it with the button here")
    work = folder / FOLDER
    if shutil.disk_usage(folder).free < release.size * 8:
        raise UpdateError(f"Not enough disk space: {release.size * 8 / 2**30:.1f} GB is needed")
    try:
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        (work / "test").touch()
    except OSError as error:
        raise UpdateError("The program folder cannot be changed. Move it out of Program Files or start CamouFlow with enough rights") from error
    package, digest, received = work / "package.zip", hashlib.sha256(), 0
    try:
        if source is None:
            stage("Downloading")
            with httpx.stream("GET", release.url, follow_redirects=True, timeout=httpx.Timeout(30, read=60)) as response, package.open("wb") as output:
                response.raise_for_status()
                for chunk in response.iter_bytes(1024 * 1024):
                    if cancelled():
                        raise UpdateError("Update cancelled")
                    received += len(chunk)
                    if received > release.size:
                        break
                    digest.update(chunk)
                    output.write(chunk)
                    progress(received, release.size)
        else:  # the copy is checked again: the file could have changed since
            with source.open("rb") as chosen, package.open("wb") as output:
                while chunk := chosen.read(1024 * 1024):
                    received += len(chunk)
                    digest.update(chunk)
                    output.write(chunk)
        if received != release.size or digest.hexdigest() != release.sha256:
            raise UpdateError("The downloaded file differs from the published one")
        stage("Checking")
        _unpack(package, work / "new")
        package.unlink()
        program = work / "new" / "CamouFlow" / PROGRAM
        if _report_version(program, work) != release.version:
            raise UpdateError("The package contains another version")
        return program
    except BaseException as error:
        shutil.rmtree(work, ignore_errors=True)
        if isinstance(error, httpx.HTTPError):
            raise UpdateError(f"The update was not downloaded: {type(error).__name__}") from error
        if isinstance(error, (zipfile.BadZipFile, OSError)):
            raise UpdateError(f"The update was not unpacked: {type(error).__name__}") from error
        raise


def hand_over(program: Path, folder: Path) -> None:
    """Start the new version as the installer. The caller must quit right after this."""
    subprocess.Popen([str(program), "--apply-update", str(folder), str(os.getpid())], cwd=str(program.parent), close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def _wait_for_exit(pid: int, seconds: float) -> bool:
    if sys.platform != "win32":
        return True
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.OpenProcess(0x00100000, False, pid)
    if not handle:
        return True
    try:
        return kernel.WaitForSingleObject(handle, int(seconds * 1000)) == 0
    finally:
        kernel.CloseHandle(handle)


def _move(source: Path, target: Path, seconds: float) -> None:
    """Rename, waiting for a scanner or a closing browser to let go of the files."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            source.rename(target)
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def replace(folder: Path, new: Path, patience: float = 60.0) -> None:
    """Put the parts from ``new`` into ``folder``. Either all of them change or none."""
    previous = folder / FOLDER / "previous"
    shutil.rmtree(previous, ignore_errors=True)
    previous.mkdir(parents=True)
    moved = []
    try:
        for part in PARTS:
            _move(folder / part, previous / part, patience)
            moved.append(part)
        for part in PARTS:
            source = new / part
            shutil.copytree(source, folder / part) if source.is_dir() else shutil.copy2(source, folder / part)
    except BaseException:
        for part in moved:
            target = folder / part
            shutil.rmtree(target, ignore_errors=True) if target.is_dir() else target.unlink(missing_ok=True)
            _move(previous / part, target, patience)
        raise


def apply_update(folder: Path, pid: int) -> int:
    """Runs inside the new version, from the updates folder."""
    log = folder / "logs" / "update.log"

    def note(text: str) -> None:
        try:
            log.parent.mkdir(exist_ok=True)
            with log.open("a", encoding="utf-8") as output:
                output.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        except OSError:
            pass

    new = Path(sys.executable).resolve().parent
    if not new.is_relative_to((folder / FOLDER).resolve()) or not (folder / PROGRAM).is_file():
        note("Refused: this is not a prepared update")
        return 1
    status = 0
    if not _wait_for_exit(pid, 120):
        note("The running version did not close; nothing was changed")
        return 1
    try:
        replace(folder, new)
        note("Updated")
    except OSError as error:
        status = 1
        note(f"Not updated, the previous version is back: {type(error).__name__}: {error}")
    subprocess.Popen([str(folder / PROGRAM)], cwd=str(folder), close_fds=True, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return status


def clean_up(folder: Path) -> None:
    """Remove what an update left behind. Called when the new version has been working for a while."""
    if (folder / PROGRAM).is_file() and (folder / "_internal").is_dir():
        shutil.rmtree(folder / FOLDER, ignore_errors=True)
