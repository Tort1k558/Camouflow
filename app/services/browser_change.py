"""Another browser for a profile that is already used: sign-ins and open tabs go along.

The program keeps a sealed snapshot of them for every browser, so the previous browser does not have to be started. Browsers
keep their data in folders of their own: nothing of the previous one is deleted, and the way back is the same step.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

from app.core import extensions, session_snapshot, site_storage
from app.services import shared_session
from app.services.team_sessions import browser_directory
from app.storage import db

NAMES = {"native": "Glint", "camoufox": "Camoufox", "cloakbrowser": "CloakBrowser"}


def engine_of(account: Mapping[str, Any]) -> str:
    return str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")


def _used(directory: Path, engine: str) -> bool:
    return (directory / ("cookies.sqlite" if engine == "camoufox" else "Default")).exists()


def previous(name: str, engine: str) -> str:
    """The browser this profile was used in before, or nothing."""
    for other in ("camoufox", "cloakbrowser", "native"):
        if other != engine and _used(browser_directory(name, other, None), other):
            return other
    return ""


def _cookies(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Browsers of two families write some fields differently, and one refused cookie must not cost the others."""
    result = []
    for row in shared_session.clean_cookies(rows, time.time()):
        row = {key: value for key, value in row.items() if key != "partitionKey"}
        if row.get("sameSite") == "None" and not row.get("secure"):
            row.pop("sameSite")  # Chromium does not take it so, Firefox does
        result.append(row)
    return result


def _settings(account: Mapping[str, Any], engine: str) -> Dict[str, Any]:
    value = account.get(db.browser_settings_key(engine)) or {}
    value = json.loads(value) if isinstance(value, str) else value
    return dict(value) if isinstance(value, dict) else {}


def _carried(account: Mapping[str, Any], old: str, new: str) -> Dict[str, Any]:
    """The language, the time zone and the extensions that the person has chosen for this profile."""
    source, target = _settings(account, old), _settings(account, new)
    if isinstance(source.get("extension_choice"), list) and "extension_choice" not in target:
        fits = {item["id"] for item in extensions.items() if new in item.get("engines", [])}
        chosen = [identifier for identifier in source["extension_choice"] if identifier in fits]
        if chosen or not source["extension_choice"]:  # an empty choice means no extensions; one that does not fit at all means nothing here
            target = {**target, "extension_choice": chosen}
    for key in ("locale", "timezone"):
        if source.get(key) and not target.get(key):
            candidate = {**target, key: source[key]}
            if new == "native":
                from app.core.native.configuration import NativeConfiguration

                try:
                    NativeConfiguration.from_settings({k: v for k, v in candidate.items() if k != "extension_choice"})
                except (ValueError, TypeError):
                    continue
            target = candidate
    return target


def change(names: List[str], engine: str) -> Dict[str, List[str]]:
    """All or none is not needed here: every profile is changed on its own, and those that cannot be are named."""
    if engine not in NAMES:
        raise ValueError("Unsupported browser engine")
    accounts = {str(row.get("name") or ""): row for row in db.db_get_accounts()}
    done, unready = [], []
    for name in names:
        account = accounts.get(name)
        if account is None:
            raise ValueError("The list of profiles has changed. Select them again")
        old = engine_of(account)
        if old == engine:
            continue
        source, target = browser_directory(name, old, None), browser_directory(name, engine, None)
        snapshot = session_snapshot.read_snapshot(source)
        if snapshot is None and _used(source, old):
            unready.append(name)  # used by a version that did not keep it, or by another Windows user
            continue
        if snapshot is not None:
            target.mkdir(parents=True, exist_ok=True)
            session_snapshot.write_snapshot(target, snapshot["tabs"], _cookies(snapshot["cookies"]), "replace")
        if engine == "native" and _used(source, old):
            target.mkdir(parents=True, exist_ok=True)
            if old == "camoufox":
                site_storage.leave(target, site_storage.read_firefox(source))
            else:
                site_storage.stage_chromium(source, target.parent)
        db.db_change_accounts({name: {"_browser_engine": engine, db.browser_settings_key(engine): _carried(account, old, engine)}})
        done.append(name)
    return {"done": done, "unready": unready}
