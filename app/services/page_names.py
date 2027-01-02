"""Names that the program needs in the window of a page while it records or while a place is shown.

A site can list the names in its window, and "camouflow" among them would tell it everything. So each time they
begin with other random letters, and they are taken away afterwards.
"""

from __future__ import annotations

import random
import string

WRITTEN = "__camouflow"  # how the scripts call them
FORGET = "start => { for (const name of Object.getOwnPropertyNames(window)) if (name.startsWith(start)) try { delete window[name] } catch (_) {} }"


def new_start() -> str:
    return "_" + "".join(random.choice(string.ascii_lowercase) for _ in range(random.randint(7, 11)))


def under(start: str, script: str) -> str:
    return script.replace(WRITTEN, start)


async def forget(start: str, frames) -> None:
    for frame in frames:
        try:
            await frame.evaluate(FORGET, start)
        except Exception:
            pass  # the page is gone, and the names with it


async def take_back(scripts: list) -> None:
    """Scripts for new pages stay in the browser until they are taken back."""
    while scripts:
        script = scripts.pop()
        try:
            await script.__aexit__(None, None, None)
        except Exception:
            pass
