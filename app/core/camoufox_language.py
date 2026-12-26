"""Camoufox in the language of its profile.

The browser is English only. Behind a German proxy a page read German as the language and got English words from the
browser itself: "Please fill out this field" where a German Firefox says it in German. Mozilla publishes signed
language packs for every version, and Camoufox takes them, but only from the second start of a profile. So a profile is
started once without a window, with the same proxy and settings. Without a pack everything stays English, as before.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import shutil
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

from app.storage.db import DATA_ROOT

LOGGER = logging.getLogger(__name__)
ADDRESS = "https://releases.mozilla.org/pub/firefox/releases/{version}/win64/xpi/{code}.xpi"
MARK = "camouflow-language.json"
LARGEST = 8 * 1024 * 1024
FIRST_START_SECONDS = 45
DOWNLOAD_SECONDS = 6
TRY_AGAIN_SECONDS = 1800  # without Mozilla every start would wait for it
_failed: Dict[str, float] = {}
PACKS = frozenset((
    'ach af an ar ast az be bg bn br bs ca cak ca-valencia cs cy da de dsb el en-CA en-GB eo es-AR es-CL es-ES es- '
    'MX et eu fa ff fi fr fur fy-NL ga-IE gd gl gn gu-IN he hi-IN hr hsb hu hy-AM ia id is it ja ka kab kk km kn ko '
    'lij lt lv mk mr ms my nb-NO ne-NP nl nn-NO oc pa-IN pl pt-BR pt-PT rm ro ru sat sc sco si sk skr sl son sq sr '
    'sv-SE szl ta te tg th tl tr trs uk ur uz vi xh zh-CN zh-TW '
).split())


def pack_code(locale: str) -> str:
    """The name Mozilla gives to the pack of this language; empty for American English and unknown ones."""
    language, _, region = str(locale or "").replace("_", "-").partition("-")
    language, region = language.lower(), region.upper()
    if language == "en" and region in {"", "US"}:
        return ""
    if f"{language}-{region}" in PACKS:
        return f"{language}-{region}"
    if language in PACKS:
        return language
    usual = {"en": "en-GB", "es": "es-MX", "pt": "pt-BR", "zh": "zh-CN", "no": "nb-NO"}.get(language)
    return usual or next((code for code in sorted(PACKS) if code.startswith(language + "-")), "")


def firefox_version(executable: str) -> str:
    """152.0.4 of "152.0.4-beta.30"."""
    try:
        text = (Path(executable).parent / "application.ini").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    found = re.search(r"^Version=(\d+(?:\.\d+)+)", text, re.M)
    return found[1] if found else ""


def _identity(code: str) -> str:
    return f"langpack-{code}@firefox.mozilla.org"


def fetch(version: str, code: str) -> Optional[Path]:
    """The pack from the folder of the program or from Mozilla. Firefox itself checks the signature."""
    path = Path(DATA_ROOT) / "language-packs" / version / f"{code}.xpi"
    if path.is_file():
        return path
    if time.monotonic() - _failed.get(str(path), -TRY_AGAIN_SECONDS) < TRY_AGAIN_SECONDS:
        return None
    try:
        with urllib.request.urlopen(ADDRESS.format(version=version, code=code), timeout=DOWNLOAD_SECONDS) as answer:
            data = answer.read(LARGEST + 1)
        with zipfile.ZipFile(io.BytesIO(data)) as pack:
            manifest = json.loads(pack.read("manifest.json"))
        settings = manifest.get("browser_specific_settings") or manifest.get("applications") or {}
        if len(data) > LARGEST or settings["gecko"]["id"] != _identity(code):
            raise ValueError("another file")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}")
        temporary.write_bytes(data)
        os.replace(temporary, path)
        return path
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        _failed[str(path)] = time.monotonic()
        LOGGER.warning("The language pack %s of Firefox %s was not loaded: %s", code, version, type(error).__name__)
        return None


def preferences(code: str) -> Dict[str, Any]:
    return {"intl.locale.requested": code, "extensions.autoDisableScopes": 0}


def _wanted(profile: Path, version: str, code: str) -> Dict[str, str]:
    # The folder is a part of it: Firefox forgets add-ons of a profile that was moved to another place.
    return {"code": code, "version": version.partition(".")[0], "folder": os.path.normcase(str(profile))}


def is_ready(profile: Path, version: str, code: str) -> bool:
    try:
        return (json.loads((profile / MARK).read_text(encoding="utf-8")) == _wanted(profile, version, code)
                and (profile / "extensions" / f"{_identity(code)}.xpi").is_file())
    except (OSError, ValueError):
        return False


async def prepare(profile: Path, executable: str, locale: str, hidden_start: Callable[[Dict[str, Any]], Awaitable[None]]) -> Dict[str, Any]:
    """Preferences for the start that follows; empty when the browser stays English. Never raises."""
    try:
        code, version = pack_code(locale), firefox_version(executable)
        if not code or not version:
            return {}
        if is_ready(profile, version, code):
            return preferences(code)
        pack = await asyncio.to_thread(fetch, version, code)
        if pack is None:
            return {}
        target = profile / "extensions" / f"{_identity(code)}.xpi"
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, pack, target)
        await asyncio.wait_for(hidden_start(preferences(code)), FIRST_START_SECONDS)
        (profile / MARK).write_text(json.dumps(_wanted(profile, version, code)), encoding="utf-8")
        return preferences(code)
    except Exception as error:  # a browser in English is better than none
        LOGGER.warning("Camoufox stays English in this start: %s", type(error).__name__)
        return {}
