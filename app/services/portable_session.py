"""Sign-ins that survive a move to another computer.

Windows protects the key of Chromium's cookies and passwords, and our snapshot of the session, for one user of one
computer. An archive with plain copies of these files opened elsewhere without a single sign-in. So the archive
carries the key itself, and the new computer protects it again for its own user.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import sys
from pathlib import Path
from typing import Dict

from app.core import session_snapshot
from app.core.cloak_search import DONE as SEARCH_MARK

LOGGER = logging.getLogger(__name__)
LOCAL_STATE = "Local State"
_PREFIX = b"DPAPI"
_PROTECTED = session_snapshot._HEADER + b"D"
_OPEN = session_snapshot._HEADER + b"P"


def keys(files: Dict[str, Path]) -> Dict[str, str]:
    """Archive name of every "Local State" -> its key. What this user cannot read is left out."""
    found = {}
    for name, path in files.items():
        if path.name != LOCAL_STATE or sys.platform != "win32":
            continue
        try:
            value = base64.b64decode(json.loads(path.read_text(encoding="utf-8"))["os_crypt"]["encrypted_key"], validate=True)
            if value.startswith(_PREFIX):
                found[name] = base64.b64encode(session_snapshot._dpapi(value[len(_PREFIX):], False)).decode("ascii")
        except (OSError, ValueError, KeyError, TypeError, binascii.Error):
            LOGGER.warning("The key of %s cannot be read; its sign-ins will not move to another computer", name)
    return found


def opened(path: Path) -> bytes | None:
    """A session snapshot without the protection of this user, or None when there is nothing to change."""
    if path.name != session_snapshot.FILE_NAME or sys.platform != "win32":
        return None
    try:
        data = path.read_bytes()
        return _OPEN + session_snapshot._dpapi(data[len(_PROTECTED):], False) if data.startswith(_PROTECTED) else None
    except OSError:
        LOGGER.warning("The session snapshot cannot be read; it will not move to another computer")
        return None


def protect(browser: Path, carried: object) -> None:
    """In a restored profile: protect the carried key and the snapshot for the user of this computer."""
    if sys.platform != "win32":
        return
    for name, key in (carried if isinstance(carried, dict) else {}).items():
        path = (browser.parent / str(name)).resolve()
        if path.name != LOCAL_STATE or not path.is_relative_to(browser.resolve()) or not path.is_file():
            raise ValueError("Unexpected key in the archive")
        raw = base64.b64decode(str(key), validate=True)
        if len(raw) != 32:
            raise ValueError("Unexpected key in the archive")
        state = json.loads(path.read_text(encoding="utf-8"))
        state.setdefault("os_crypt", {})["encrypted_key"] = base64.b64encode(_PREFIX + session_snapshot._dpapi(raw, True)).decode("ascii")
        path.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for path in browser.rglob(session_snapshot.FILE_NAME):
        data = path.read_bytes()
        if data.startswith(_OPEN):
            path.write_bytes(_PROTECTED + session_snapshot._dpapi(data[len(_OPEN):], True))
    for path in browser.rglob(SEARCH_MARK):
        path.unlink()  # the new computer may drop protected settings; the search engine is then chosen again
