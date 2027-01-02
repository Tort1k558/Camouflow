"""Names that may stand in double braces in a step, so that nobody writes them from memory."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping

from app.services import two_factor

ALWAYS = ("name", two_factor.VARIABLE, "timestamp", "cookies")
_OPEN = re.compile(r"\{\{\s*([\w.-]*)$")
_WHOLE = re.compile(r"\{\{\s*([\w.-]+)\s*\}\}")
_WORD = re.compile(r"[\w.-]+")


def known(accounts: Iterable[Mapping[str, Any]], steps: Iterable[Mapping[str, Any]], shared: Iterable[str] = ()) -> List[str]:
    """What most profiles have comes first, then what earlier steps save, then common values."""
    counted: Counter = Counter()
    secret = False
    for account in accounts:
        variables = two_factor.variables_of(account)
        counted.update(str(name) for name in variables if str(name) != "name")
        secret = secret or bool(two_factor.find(variables)[1])
    names: Dict[str, None] = dict.fromkeys(name for name, _ in counted.most_common())
    for step in steps:
        made = [step.get(key) for key in ("to_var", "response_var", "result_var")]
        if step.get("action") == "set_var":
            made.append(step.get("name") or step.get("variable") or step.get("var"))
        if step.get("action") in ("parse_var", "pop_shared"):
            made.extend(_WHOLE.findall(str(step.get("pattern") or step.get("targets_string") or "")))
        made.extend(row.get("name") for row in step.get("inputs") or [] if isinstance(row, Mapping))
        names.update(dict.fromkeys(str(name).strip() for name in made if name))
    names.update(dict.fromkeys(map(str, shared)))
    if secret:
        names[two_factor.VARIABLE] = None
    names["name"] = None
    return [name for name in names if _WORD.fullmatch(name)]  # others cannot be written in braces


def offer(before: str, names: List[str], empty: bool = False, limit: int = 8) -> List[str]:
    """Names for the braces that are open before the cursor; for an empty field all of them when `empty`."""
    if not before.strip():
        return names[:limit] if empty else []
    begun = _OPEN.search(before)
    if not begun:
        return []
    part = begun[1].lower()
    return sorted((name for name in names if part in name.lower()), key=lambda name: not name.lower().startswith(part))[:limit]


def unknown(text: str, names: List[str]) -> str:
    return next((name for name in _WHOLE.findall(text or "") if name not in names and name not in ALWAYS), "")
