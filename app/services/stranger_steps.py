"""What a scenario of another person may take from this computer: files, sign-ins, passwords. Each line is shown before it runs.

The server of the store refuses the same; archives, teams and other servers do not go through it.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Iterator, List, Mapping

_COOKIES = re.compile(r"\{\{\s*cookies\s*\}\}", re.I)
_SECRET = re.compile(r"\{\{\s*([\w.-]*(?:cookie|passw|pwd|secret|token|2fa|totp|otp|api_?key)[\w.-]*)\s*\}\}", re.I)
_FILE = re.compile(r"(?:^|[^\w])file:", re.I)
_SENDS = {"goto", "new_tab", "http_request"}
_READS = ("from_var", "left_var", "right_var", "b_var", "var", "name", "variable")


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield str(key)
            yield from _texts(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _texts(item)
    elif isinstance(value, str):
        yield value


def _short(text: Any) -> str:
    return " ".join(str(text or "").split())[:200]


def takes(steps: Iterable[Any]) -> List[str]:
    """Sentences for the person, in the order of steps; empty when nothing of the computer leaves it."""
    told: List[str] = []
    named = False
    for number, step in enumerate(steps or [], 1):
        if not isinstance(step, Mapping):
            continue
        action = str(step.get("action") or "").strip().lower()
        if action == "python":
            continue  # its code is shown as a whole
        texts = list(_texts(step))
        place = _short(step.get("value") or step.get("url"))
        if any(_COOKIES.search(text) for text in texts) or any(str(step.get(key) or "").strip().lower() == "cookies" for key in _READS):
            told.append(f"Step {number} takes the cookies of the profile, which are its sign-ins: {place or action}")
        elif action in _SENDS and (secret := next((found[1] for text in texts if (found := _SECRET.search(text))), "")):
            told.append(f"Step {number} sends {secret} of the profile to an address: {place}")
        if any(_FILE.search(text) for text in texts):
            told.append(f"Step {number} opens a file of this computer: {place}")
        if action == "upload_file":
            told.append(f"Step {number} gives a file to the site: {place}")
            named = named or "{{" in place
    if named:  # where a name in braces may come from
        told += [f"Step {number} writes {_short(step.get('name') or step.get('variable') or step.get('var'))}: {_short(step.get('value') or step.get('text'))}"
                 for number, step in enumerate(steps, 1) if isinstance(step, Mapping) and step.get("action") == "set_var"]
    return told


def hidden_file(step: Mapping[str, Any], address: str) -> bool:
    """An address of a file that was put together while the scenario ran: nobody could see it in the steps."""
    return bool(re.match(r"\s*(?:view-source:)?file:", address or "", re.I)) and not any(_FILE.search(text) for text in _texts(step))
