"""Browser extensions shared by the profiles of this computer.

An extension is added once, from a store link or a file, and every profile of a suitable browser
loads it at its next launch. Packages are unpacked into their own folder per version; a folder that
is no longer used is removed at the next start of the application, never under a running browser.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

from app.core.extension_start import SCRIPT
from app.storage.db import DATA_ROOT, _atomic_write_text, _unsafe_windows_name

LOGGER = logging.getLogger(__name__)
MAX_PACKAGE = 200 * 1024 * 1024
MAX_UNPACKED = 800 * 1024 * 1024
MAX_FILES = 20000
# The Chrome store chooses a package by browser version; this only has to be recent.
CHROMIUM_VERSION = "159.0.8154.113"
ENGINE_NAMES = {"camoufox": "Camoufox", "cloakbrowser": "CloakBrowser", "native": "Glint"}
_CHROME_ID = re.compile(r"[a-p]{32}")
_LOCK = threading.RLock()
KEYS = "keys.json"
OWN_KEY = b"camouflow:"  # a key given here and not by the author of the extension


def root() -> Path:
    return Path(DATA_ROOT) / "extensions"


def _load() -> List[Dict[str, Any]]:
    try:
        items = json.loads((root() / "index.json").read_text(encoding="utf-8"))["items"]
        return [item for item in items if isinstance(item, dict) and item.get("id") and item.get("folder")]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        LOGGER.warning("The list of extensions cannot be read")
        return []


def _save(items: List[Dict[str, Any]]) -> None:
    root().mkdir(parents=True, exist_ok=True)
    _atomic_write_text(root() / "index.json", json.dumps({"items": items}, ensure_ascii=False, indent=1))


def _folder(item: Dict[str, Any]) -> Optional[Path]:
    base = root().resolve()
    path = (base / str(item["folder"])).resolve()
    return path if path != base and path.is_relative_to(base) and (path / "manifest.json").is_file() else None


def items() -> List[Dict[str, Any]]:
    with _LOCK:
        return sorted(_load(), key=lambda item: str(item.get("name") or "").casefold())


def is_wanted(item: Dict[str, Any], chosen: Any = None) -> bool:
    """A profile either follows the common switches (no list) or has its own list of ids."""
    return item["id"] in chosen if isinstance(chosen, list) else bool(item.get("enabled", True))


def is_used(item: Dict[str, Any], chosen: Any = None) -> bool:
    """One that came from another computer runs nowhere, also in a profile with its own list, until a person switches it on."""
    return not item.get("brought") and is_wanted(item, chosen)


def changes_proxy(folder: Optional[Path]) -> bool:
    """A free VPN, for example. It silently takes a profile off its own proxy, and sites see another address."""
    try:
        manifest = _json(folder / "manifest.json") if folder else {}
    except (OSError, ValueError):
        return False
    return any("proxy" in (manifest.get(name) or []) for name in ("permissions", "optional_permissions"))


def guarded(identifier: str) -> bool:
    with _LOCK:
        return any(changes_proxy(_folder(item)) for item in _load() if item["id"] == identifier)


def enabled_paths(engine: str, chosen: Any = None, proxied: bool = False) -> List[str]:
    """Folders to load in this browser for a profile with this choice. One that changes the proxy stays out where there is one."""
    with _LOCK:
        found = [(item, _folder(item)) for item in _load() if is_used(item, chosen) and engine in item.get("engines", [])]
    for item, path in found:
        if path is None:
            LOGGER.warning("Extension %s is missing on disk and is skipped", item.get("name"))
    paths = []
    for item, path in found:
        if path is not None and proxied and changes_proxy(path):
            LOGGER.warning("Extension %s can change the proxy and is not loaded in a profile that has its own", item.get("name"))
        elif path is not None:
            paths.append(path)
    if engine != "camoufox":
        for path in paths:
            try:
                _greet_once(path)
            except (OSError, ValueError):  # it works as before, with its page at every start
                LOGGER.warning("The start of an extension is left as it is")
    return [str(path) for path in paths]


START = "camouflow-start.js"


def _greet_once(folder: Path) -> None:
    """Put our few lines before the background worker. They stand next to it, so that its relative addresses stay true."""
    with _LOCK:
        manifest = _json(folder / "manifest.json")
        background = manifest.get("background")
        worker = background.get("service_worker") if isinstance(background, dict) else None
        if not isinstance(worker, str) or PurePosixPath(worker).name == START:
            return
        parts = PurePosixPath(worker.lstrip("/")).parts
        if not parts or ".." in parts or not folder.joinpath(*parts).is_file():
            return
        name = json.dumps("./" + parts[-1])
        if background.get("type") == "module":  # imports run in their order, before anything else in the file
            quiet = START.replace(".js", "-quiet.js")
            _atomic_write_text(folder.joinpath(*parts[:-1], quiet), SCRIPT)
            text = f'import "./{quiet}"\nimport {name}\n'
        else:
            text = f"{SCRIPT}importScripts({name})\n"
        _atomic_write_text(folder.joinpath(*parts[:-1], START), text)
        manifest["background"] = {**background, "service_worker": "/".join([*parts[:-1], START])}
        _atomic_write_text(folder / "manifest.json", json.dumps(manifest, ensure_ascii=False))


def set_enabled(identifier: str, enabled: bool) -> None:
    with _LOCK:
        _save([{**{key: value for key, value in item.items() if key != "brought" or not enabled}, "enabled": bool(enabled)} if item["id"] == identifier else item for item in _load()])


def remove(identifier: str) -> None:
    with _LOCK:
        _save([item for item in _load() if item["id"] != identifier])


def clean_unused() -> None:
    """Delete folders nothing refers to. Call only while no browser of this application runs."""
    with _LOCK:
        if not root().is_dir():
            return
        index = root() / "index.json"
        if index.exists():
            try:
                json.loads(index.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return  # a damaged list must not cost the extensions themselves
        used = {str(item["folder"]) for item in _load()}
        for path in root().iterdir():
            if path.is_dir() and not path.is_symlink() and not path.is_junction() and path.name not in used:
                shutil.rmtree(path, ignore_errors=True)


def store_package(text: str) -> Tuple[str, Optional[Dict[str, str]], str]:
    """Address and parameters of the package behind a store link, and the expected Chrome id."""
    text = str(text or "").strip()
    address = urlsplit(text if "//" in text or _CHROME_ID.fullmatch(text) else "https://" + text)
    parts = [part for part in address.path.split("/") if part]
    identifier = text if _CHROME_ID.fullmatch(text) else ""
    if address.hostname in {"chromewebstore.google.com", "chrome.google.com"} and "detail" in parts:
        identifier = next((part for part in parts if _CHROME_ID.fullmatch(part)), "")
    if identifier:
        return "https://clients2.google.com/service/update2/crx", {
            "response": "redirect", "prodversion": CHROMIUM_VERSION, "acceptformat": "crx2,crx3", "x": f"id={identifier}&uc"}, identifier
    if address.hostname == "addons.mozilla.org" and "addon" in parts[:-1]:
        slug = parts[parts.index("addon") + 1]
        if re.fullmatch(r"[\w@.{}~%+-]{1,120}", slug):
            return f"https://addons.mozilla.org/firefox/downloads/latest/{slug}/latest.xpi", None, ""
    raise ValueError("Paste a link to an extension in the Chrome Web Store or Firefox Add-ons")


def _download(url: str, params: Optional[Dict[str, str]]) -> bytes:
    import httpx

    data = io.BytesIO()
    try:
        with httpx.stream("GET", url, params=params, follow_redirects=True, timeout=httpx.Timeout(30, read=60)) as response:
            if response.status_code in (204, 404):
                raise ValueError("The store has no such extension")
            response.raise_for_status()
            if response.url.scheme != "https":
                raise ValueError("The store did not answer over HTTPS")
            for chunk in response.iter_bytes():
                data.write(chunk)
                if data.tell() > MAX_PACKAGE:
                    raise ValueError("The extension is too large")
    except httpx.HTTPError as error:
        raise ValueError(f"The store cannot be reached: {type(error).__name__}") from error
    return data.getvalue()


def _fields(data: bytes) -> Iterator[Tuple[int, bytes]]:
    """Length-delimited fields of a protocol buffer message."""
    position = 0

    def number() -> int:
        nonlocal position
        value = shift = 0
        while True:
            byte = data[position]
            position += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return value
            if shift > 63:
                raise ValueError("Damaged extension package")

    while position < len(data):
        tag = number()
        if tag & 7 != 2:
            raise ValueError("Damaged extension package")
        length = number()
        if position + length > len(data):
            raise ValueError("Damaged extension package")
        yield tag >> 3, data[position:position + length]
        position += length


def _open_crx(data: bytes) -> Tuple[bytes, bytes]:
    """The archive inside a Chrome package and the public key that gives the extension its id."""
    try:
        if int.from_bytes(data[4:8], "little") != 3:
            raise ValueError("This Chrome package format is not supported")
        size = int.from_bytes(data[8:12], "little")
        header = list(_fields(data[12:12 + size]))
        signed = next(value for number, value in header if number == 10000)
        wanted = next(value for number, value in _fields(signed) if number == 1)
        for number, proof in header:
            if number in (2, 3):
                key = next((value for field, value in _fields(proof) if field == 1), b"")
                if hashlib.sha256(key).digest()[:16] == wanted:
                    return data[12 + size:], key
    except (IndexError, StopIteration):
        pass
    raise ValueError("Damaged extension package")


def chrome_id(key: bytes) -> str:
    return "".join(chr(ord("a") + int(digit, 16)) for digit in hashlib.sha256(key).hexdigest()[:32])


def path_id(folder: Path) -> str:
    """The id Chromium gives to an unpacked extension without a key."""
    path = str(folder)
    path = path[:1].upper() + path[1:]
    return chrome_id(path.encode("utf-16-le"))


def bring_data(browser_directory: Path) -> int:
    """Extensions that got a lasting id find what they had stored under the former one. Call while the browser is closed.

    The former data stays; data under the new id is never touched.
    """
    moved = 0
    for item in _load():
        folder = _folder(item) if item.get("former") else None
        if folder is None:
            continue
        try:
            identity = chrome_id(base64.b64decode(_json(folder / "manifest.json")["key"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for kind in ("Local Extension Settings", "Sync Extension Settings"):
            place = Path(browser_directory) / "Default" / kind
            source = next((place / old for old in reversed(item["former"]) if _CHROME_ID.fullmatch(str(old)) and (place / str(old)).is_dir()), None)
            if source is None or (place / identity).exists():
                continue
            fresh = place / f"{identity}.new"
            shutil.rmtree(fresh, ignore_errors=True)
            shutil.copytree(source, fresh, ignore=shutil.ignore_patterns("LOCK"))
            fresh.rename(place / identity)
            moved += 1
    return moved


def _unpack(data: bytes, target: Path) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = [info for info in archive.infolist() if not info.is_dir()]
            if len(members) > MAX_FILES or sum(info.file_size for info in members) > MAX_UNPACKED:
                raise ValueError("The extension is too large")
            names = [PurePosixPath(info.filename.replace("\\", "/")) for info in members]
            # A zipped folder keeps everything one level deeper.
            tops = {name.parts[0] for name in names if name.parts}
            nested = PurePosixPath("manifest.json") not in names and len(tops) == 1 and all(len(name.parts) > 1 for name in names)
            for info, name in zip(members, names):
                parts = name.parts[1:] if nested else name.parts
                if not parts or name.is_absolute() or ".." in parts or any(":" in part or _unsafe_windows_name(part) for part in parts):
                    raise ValueError("The package contains an unsafe file name")
                if parts[0] == "_metadata":  # store signatures; Chromium refuses them in an unpacked extension
                    continue
                path = target.joinpath(*parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, path.open("wb") as output:
                    shutil.copyfileobj(source, output)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as error:
        raise ValueError("This file is not an extension package") from error


def _json(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8-sig")
    try:
        value = json.loads(text)
    except ValueError:  # browsers allow comment lines here
        value = json.loads("\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//")))
    if not isinstance(value, dict):
        raise ValueError("not an object")
    return value


def _translate(folder: Path, manifest: Dict[str, Any], text: Any) -> str:
    text = str(text or "")
    match = re.fullmatch(r"__MSG_(\w+)__", text)
    if not match:
        return text
    for locale in ("en", "en_US", str(manifest.get("default_locale") or "")):
        path = folder / "_locales" / locale / "messages.json"
        if locale and re.fullmatch(r"\w+", locale) and path.is_file():
            try:
                messages = {key.lower(): value for key, value in _json(path).items()}
                return str(messages[match.group(1).lower()]["message"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return ""


def _engines(manifest: Dict[str, Any], origin: str) -> List[str]:
    """Browsers that can run it. A store decides by itself; a file is judged by its manifest."""
    version = manifest.get("manifest_version")
    background = manifest.get("background") if isinstance(manifest.get("background"), dict) else {}
    settings = manifest.get("browser_specific_settings") or manifest.get("applications") or {}
    firefox = origin == "firefox" or (not origin and (not background.get("service_worker") or bool(background.get("scripts"))))
    chromium = origin == "chromium" or (not origin and not ("gecko" in settings and "scripts" in background and version == 3 and not background.get("service_worker")))
    result = ["camoufox"] if firefox else []
    if chromium:
        result.append("cloakbrowser")
        if version == 3:  # current Chromium no longer runs the second version
            result.append("native")
    return result


def _changing_addresses(manifest: Dict[str, Any]) -> None:
    """An extension that puts a file of its own into pages shows its id there. The id is the same in all profiles of
    this computer and nowhere else, so two accounts could be linked by it. With this switch the address of such files
    is another one in every profile and at every start. Extensions of the stores have one id for everybody."""
    resources = manifest.get("web_accessible_resources")
    if manifest.get("manifest_version") == 3 and isinstance(resources, list):
        for entry in resources:
            if isinstance(entry, dict):
                entry.setdefault("use_dynamic_url", True)


def _own_key(identifier: str, brought: str = "") -> str:
    """The same for every version of an extension, and another one on every computer.

    Made from the name it would be equal for all users of CamouFlow, and a site that looks for extensions by id would know them.
    It outlives the removal of the extension, so that its data is found when it is added again.
    """
    with _LOCK:
        path = root() / KEYS
        try:
            known = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            known = {}
        known = known if isinstance(known, dict) else {}
        if not isinstance(known.get(identifier), str):
            known[identifier] = brought or base64.b64encode(OWN_KEY + os.urandom(24)).decode()
            _atomic_write_text(path, json.dumps(known, ensure_ascii=False))
        return known[identifier]


def _register(folder: Path, origin: str, source: str, key: bytes = b"") -> Dict[str, Any]:
    try:
        manifest = _json(folder / "manifest.json")
    except FileNotFoundError:
        raise ValueError("There is no manifest.json, so this is not an extension") from None
    except (OSError, ValueError) as error:
        raise ValueError("The extension's manifest.json cannot be read") from error
    if manifest.get("manifest_version") not in (2, 3) or manifest.get("theme"):
        raise ValueError("Themes and very old extensions are not supported")
    if key:
        # An unpacked extension gets its store id, and with it its saved data, from this key.
        manifest["key"] = base64.b64encode(key).decode()
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    name = _translate(folder, manifest, manifest.get("name")) or "Extension"
    settings = manifest.get("browser_specific_settings") or manifest.get("applications") or {}
    gecko = (settings.get("gecko") or {}).get("id") if isinstance(settings, dict) and isinstance(settings.get("gecko") or {}, dict) else ""
    identity = chrome_id(key) if key else str(gecko or manifest.get("key") or name)
    identifier = f"{origin or 'file'}:{identity}"
    engines = _engines(manifest, origin)
    if not key and not manifest.get("key") and {"native", "cloakbrowser"} & set(engines):
        # From a .zip or a folder: without a key the id comes from the path, and every update is a new folder. A wallet was empty after it.
        manifest["key"] = _own_key(identifier)
        _changing_addresses(manifest)
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    if not engines:
        raise ValueError("None of the browsers can run this extension")
    with _LOCK:
        current = _load()
        previous = next((item for item in current if item["id"] == identifier), {})
        former = [str(value) for value in previous.get("former", [])]
        if manifest.get("key") and previous:
            old = _folder(previous)
            try:
                if old is not None and not _json(old / "manifest.json").get("key"):
                    former.append(path_id(old))
            except (OSError, ValueError):
                pass
        item = {"id": identifier, "name": name[:120], "version": str(manifest.get("version") or "")[:40],
                "description": _translate(folder, manifest, manifest.get("description"))[:300], "engines": engines,
                "source": source, "folder": folder.name, "enabled": previous.get("enabled", True), **({"former": former[-5:]} if former else {})}
        _save([other for other in current if other["id"] != identifier] + [item])
    return item


def _install(origin: str, source: str, fill: Callable[[Path], Optional[bytes]]) -> Dict[str, Any]:
    root().mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="ext-", dir=root()))
    try:
        return _register(folder, origin, source, fill(folder) or b"")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def add_from_store(link: str) -> Dict[str, Any]:
    url, params, identifier = store_package(link)
    data = _download(url, params)

    def fill(folder: Path) -> Optional[bytes]:
        if not identifier:
            _unpack(data, folder)
            return None
        if data[:4] != b"Cr24":
            raise ValueError("The store did not return an extension")
        archive, key = _open_crx(data)
        if chrome_id(key) != identifier:
            raise ValueError("The store returned a different extension")
        _unpack(archive, folder)
        return key

    return _install("chromium" if identifier else "firefox", str(link).strip(), fill)


def add_from_file(path: Path) -> Dict[str, Any]:
    """A .crx, .xpi or .zip package, or manifest.json of an unpacked extension."""
    path = Path(path)
    if path.name.lower() == "manifest.json":
        path = path.parent
    if not path.exists():
        raise ValueError("The file does not exist")
    if path.is_dir():
        if any(folder == path.resolve() or folder.is_relative_to(path.resolve()) for folder in [root().resolve()]):
            raise ValueError("Choose the folder of one extension")

        def copy(folder: Path) -> None:
            files = [item for item in path.rglob("*") if item.is_file() and not item.is_symlink()]
            if len(files) > MAX_FILES or sum(item.stat().st_size for item in files) > MAX_UNPACKED:
                raise ValueError("The extension is too large")
            for item in files:
                target = folder / item.relative_to(path)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(item, target)

        return _install("", "", copy)
    if path.stat().st_size > MAX_PACKAGE:
        raise ValueError("The extension is too large")
    data = path.read_bytes()

    def fill(folder: Path) -> Optional[bytes]:
        archive, key = _open_crx(data) if data[:4] == b"Cr24" else (data, None)
        _unpack(archive, folder)
        return key

    return _install("chromium" if data[:4] == b"Cr24" else "firefox" if path.suffix.lower() == ".xpi" else "", "", fill)
