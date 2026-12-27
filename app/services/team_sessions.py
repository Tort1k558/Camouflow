"""Take the team's sign-ins when a profile opens and give them back when it closes.

Called by everything that opens a team profile: by hand, by a scenario, by the recorder and by
an AI task. `begin` runs right after the profile lock is taken, `finish` right before it is
released. Neither ever stops the work: when sharing fails, the profile opens with the sign-ins
of this computer and the person is told why.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from app.core import session_snapshot
from app.services import glint_about, shared_session
from app.services.server_client import ServerClient, ServerClientError
from app.services.shared_session import Local, Place, SharedSessionError
from app.storage import db

LOGGER = logging.getLogger(__name__)
STATE_FILE = "camouflow-shared.json"


# ── the key on this computer ──

def _setting(client: ServerClient) -> str:
    # Per account: signing out does not lose the key, and the next person on this computer does not get it.
    place = json.dumps([client.session.url, client.session.team_id, client.session.email.lower()]).encode("utf-8")
    return "team_session_key:" + hashlib.sha256(place).hexdigest()[:32]


def saved_key(client: ServerClient) -> Optional[bytes]:
    """The team key, readable only by this Windows user."""
    value = db.db_get_setting(_setting(client)) or ""
    if not value or sys.platform != "win32":
        return None
    try:
        key = session_snapshot._dpapi(base64.b64decode(value, validate=True), False)
    except (OSError, ValueError):
        return None
    return key if len(key) == shared_session.KEY_BYTES else None


def _save_key(client: ServerClient, key: bytes) -> None:
    if sys.platform != "win32":
        raise SharedSessionError("Team sign-ins need Windows data protection")
    db.db_set_setting(_setting(client), base64.b64encode(session_snapshot._dpapi(key, True)).decode("ascii"))


def forget_key(client: ServerClient) -> None:
    db.db_set_setting(_setting(client), "")


def server_key(client: ServerClient) -> dict[str, Any]:
    """An older server does not know about team sign-ins: for the app that means they are off."""
    try:
        return client.session_key()
    except ServerClientError as exc:
        if str(exc).startswith("404"):
            return {"key_id": None, "sessions": 0, "unsupported": True}
        raise


def status(client: ServerClient) -> dict[str, Any]:
    info = server_key(client)
    key = saved_key(client)
    state = "unsupported" if info.get("unsupported") else "off" if not info.get("key_id") else "ready" if key and shared_session.key_id(key) == info["key_id"] else "need_key"
    return {"state": state, "sessions": int(info.get("sessions") or 0)}


def turn_on(client: ServerClient) -> str:
    """Make a key, or replace the current one: every session sealed with the old key is forgotten by the server."""
    text = shared_session.new_team_key()
    key = shared_session.parse_team_key(text)
    info = server_key(client)
    if info.get("unsupported"):
        raise SharedSessionError("The team server does not support shared sign-ins yet")
    client.set_session_key(shared_session.key_id(key), info.get("key_id"))
    _save_key(client, key)
    return text


def enter_key(client: ServerClient, text: str) -> None:
    key = shared_session.parse_team_key(text)
    if shared_session.key_id(key) != server_key(client).get("key_id"):
        raise SharedSessionError("This key belongs to another team or has been replaced")
    _save_key(client, key)


def key_text(client: ServerClient) -> str:
    key = saved_key(client)
    return shared_session._format(key) if key else ""


def turn_off(client: ServerClient) -> None:
    client.delete_session_key()
    forget_key(client)


# ── one opening of one profile ──

def browser_directory(name: str, engine: str, scope: Optional[dict]) -> Path:
    """The same folder BrowserInterface uses for this profile and browser."""
    root = db.checked_profile_storage(name, scope)
    return root if engine == "camoufox" else root / engine


def _read_state(directory: Path) -> Local:
    try:
        value = json.loads((directory / STATE_FILE).read_text(encoding="utf-8"))["revision"]
        return Local(value if type(value) is int and value >= 0 else 0)
    except (OSError, ValueError, KeyError, TypeError):
        return Local()


def _write_state(directory: Path, revision: int) -> None:
    target = directory / STATE_FILE
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"revision": revision}), encoding="utf-8")
    temporary.replace(target)


class TeamSession:
    def __init__(self, client: ServerClient, key: bytes, profile_id: str, engine: str, directory: Path, notify: Callable[[str], None]) -> None:
        self.client, self.key, self.profile_id, self.engine, self.directory, self.notify = client, key, profile_id, engine, directory, notify
        self.server_revision, self.server_has_data = 0, False

    def _place(self, revision: int) -> Place:
        return Place(self.client.session.team_id, self.profile_id, self.engine, revision)

    def take(self) -> bool:
        row = self.client.read_profile_session(self.profile_id, self.engine)
        self.server_revision, self.server_has_data = int(row.get("revision") or 0), bool(row.get("data"))
        local = _read_state(self.directory)
        if shared_session.on_open(local, self.server_revision, self.server_has_data) != "take":
            return False
        try:
            sealed = base64.b64decode(str(row["data"]), validate=True)
        except ValueError:
            raise SharedSessionError("The shared session is damaged") from None
        cookies, device = shared_session.unseal_all(self.key, self._place(self.server_revision), sealed, time.time())
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.engine == "native" and device:
            glint_about.take(self.directory.parent, device)  # the same sign-in from the same computer, whoever opens it
        own = session_snapshot.read_snapshot(self.directory) or {"tabs": [], "cookies": []}
        # The first time, this person's own sign-ins stay and the team's are added over them.
        apply = "replace" if local.revision else "merge"
        if apply == "merge":
            taken = {session_snapshot._cookie_key(cookie) for cookie in cookies}
            cookies = [cookie for cookie in own["cookies"] if session_snapshot._cookie_key(cookie) not in taken] + cookies
        session_snapshot.write_snapshot(self.directory, own["tabs"], cookies, apply)
        _write_state(self.directory, self.server_revision)
        return True

    def give(self) -> bool:
        snapshot = session_snapshot.read_snapshot(self.directory)
        if snapshot is None or snapshot["apply"]:
            return False  # the browser never opened, so there is nothing new
        revision = shared_session.on_close(_read_state(self.directory), self.server_revision, self.server_has_data)
        if revision is None:
            return False
        sealed = shared_session.seal(self.key, self._place(revision), snapshot["cookies"], time.time(), glint_about.read(self.directory.parent) if self.engine == "native" else None)
        self.client.save_profile_session(self.profile_id, self.engine, shared_session.key_id(self.key), revision, base64.b64encode(sealed).decode("ascii"))
        _write_state(self.directory, revision)
        if self.engine == "native":
            glint_about.sent(self.directory.parent)
        return True

    def finish(self) -> None:
        try:
            self.give()
        except (ServerClientError, SharedSessionError, OSError, ValueError) as exc:
            LOGGER.warning("Team sign-ins were not saved: %s", type(exc).__name__)
            self.notify(f"Sign-ins of this profile were not shared with the team: {exc}")


def begin(client: Optional[ServerClient], account: dict, profile_id: str, notify: Callable[[str], None]) -> Optional[TeamSession]:
    """Call right after the lock is taken. None means the team does not share sign-ins, or this computer cannot."""
    if client is None:
        return None
    engine = str(account.get("_browser_engine") or account.get("browser_engine") or "camoufox")
    try:
        info = server_key(client)
        if not info.get("key_id"):
            return None
        settings = account.get(db.browser_settings_key(engine)) or {}
        if isinstance(settings, str):
            settings = json.loads(settings)
        if not settings.get("persistent_context", True):
            return None  # this profile is set to forget everything
        key = saved_key(client)
        if key is None or shared_session.key_id(key) != info["key_id"]:
            notify("This team shares sign-ins. Enter the team key on the Account page to use them")
            return None
        session = TeamSession(client, key, profile_id, engine, browser_directory(str(account["name"]), engine, account.get("_storage_scope")), notify)
        session.take()
        return session
    except (ServerClientError, SharedSessionError, OSError, ValueError) as exc:
        LOGGER.warning("Team sign-ins were not loaded: %s", type(exc).__name__)
        notify(f"Opened with the sign-ins of this computer: {exc}")
        return None
