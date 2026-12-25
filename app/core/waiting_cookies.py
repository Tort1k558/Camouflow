"""Cookies brought from another browser wait beside the profile until it is opened for the first time.

Starting a hundred browsers only to store cookies would take an hour. The file holds sign-ins, just as the
profile itself does, and is removed as soon as the browser has taken them.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List

from app.storage.db import _atomic_write_text

NAME = "cookies-to-import.json"


def read(profile_dir: Path) -> List[Dict[str, Any]]:
    try:
        rows = json.loads((Path(profile_dir) / NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def leave(profile_dir: Path, cookies: List[Dict[str, Any]]) -> None:
    """Add to those that already wait; a newer value of the same cookie wins."""
    key = lambda row: (row.get("domain"), row.get("path"), row.get("name"))  # noqa: E731
    rows = {key(row): row for row in [*read(profile_dir), *cookies]}
    _atomic_write_text(Path(profile_dir) / NAME, json.dumps(list(rows.values()), ensure_ascii=False))


async def apply(profile_dir: Path, context: Any, logger: Any) -> int:
    """Give the waiting cookies to the browser. Those that a browser refuses are skipped, the others are not lost."""
    cookies = read(profile_dir)
    if not cookies and not (Path(profile_dir) / NAME).exists():
        return 0
    now = time.time()
    cookies = [row for row in cookies if not 0 <= row.get("expires", -1) <= now]
    added = len(cookies)
    if cookies:
        try:
            await context.add_cookies(cookies)
        except Exception:
            added = 0
            for cookie in cookies:
                try:
                    await context.add_cookies([cookie])
                    added += 1
                except Exception:
                    logger.warning("The browser refused an imported cookie of %s", cookie.get("domain"))
            if not added:
                raise RuntimeError("The browser refused all imported cookies")
    (Path(profile_dir) / NAME).unlink(missing_ok=True)
    return added
