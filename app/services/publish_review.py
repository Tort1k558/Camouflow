"""What of a scenario everybody would read after it is published: passwords stop it, other personal things are shown first."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List, Tuple

from app.services.diagnostics import redact_secrets

_SECRET_FIELD = re.compile(r"pass|pwd|passwd|secret|token|api.?key|otp|2fa|totp|cvv|cvc|парол|секрет", re.I)
_MAIL = re.compile(r"\b[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+\b")
_PHONE = re.compile(r"(?<![\w.,/-])\+\d[\d\s()\-]{8,16}\d(?![\w.])")
_CARD = re.compile(r"(?<![\d.,])(?:\d[ -]?){15,16}(?![\d.,])")
_HOME = re.compile(r"[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+[^\\/\r\n\"']+", re.I)
_LOGIN_IN_ADDRESS = re.compile(r"\b\w+://[^/\s:@{]+:[^/\s@{]+@")
_KEY_IN_ADDRESS = re.compile(r"[?&](?:[\w-]*(?:token|key|auth|sid|session|secret|signature)[\w-]*)=([^&\s{]{8,})", re.I)
_TYPED = ("type", "select_option")


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _card(text: str) -> bool:
    for found in _CARD.findall(text):
        digits = [int(letter) for letter in found if letter.isdigit()]
        if len(digits) in (15, 16) and sum(sum(divmod(2 * d, 10)) if n % 2 else d for n, d in enumerate(reversed(digits))) % 10 == 0:
            return True
    return False


def review(steps: List[Dict[str, Any]]) -> List[Tuple[int, str, bool]]:
    """Number of the step, what is wrong with it, and whether it may not be published so."""
    found: List[Tuple[int, str, bool]] = []
    for number, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        texts = list(_strings(step))
        whole = "\n".join(texts)
        typed = str(step.get("value") or "") if step.get("action") in _TYPED else ""
        own = typed.strip() != "" and "{{" not in typed
        about = " ".join(str(step.get(key) or "") for key in ("selector", "label", "name", "description"))
        if own and step.get("action") == "type" and _SECRET_FIELD.search(about) or redact_secrets(whole) != whole or _LOGIN_IN_ADDRESS.search(whole):
            found.append((number, "a password or a key is written here. Put a variable instead of it", True))
            continue
        if _card(whole):
            found.append((number, "the number of a bank card is written here. Put a variable instead of it", True))
            continue
        if _KEY_IN_ADDRESS.search(whole):
            found.append((number, "the address has a key in it, which can open your account", False))
        if _MAIL.search(whole):
            found.append((number, "an e-mail address is written here", False))
        if _PHONE.search(whole):
            found.append((number, "a phone number is written here", False))
        if _HOME.search(whole):
            found.append((number, "a folder of your computer is written here, and your name in it", False))
        if own and not any(row[0] == number for row in found) and step.get("action") == "type":
            found.append((number, "this text is always the same: " + typed.strip().replace("\n", " ")[:60], False))
    return found
