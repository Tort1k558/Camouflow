"""Codes of two-factor sign-in (TOTP, RFC 6238), counted on this computer from the secret of a profile."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import struct
import time
from typing import Any, Dict, Mapping, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

VARIABLE = "2fa_code"  # what a scenario writes as {{2fa_code}}
KEYS = ("secret_key", "totp_secret", "twofa_secret", "2fa_secret", "two_factor_secret", "otp_secret", "totp", "2fa", "twofa")
_HASHES = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}


def _parse(secret: str) -> Tuple[bytes, int, int, Any]:
    """Letters in any case and with spaces, or the otpauth:// address from a QR code."""
    text, digits, period, algorithm = str(secret or "").strip(), 6, 30, "SHA1"
    if text.lower().startswith("otpauth:"):
        parts = urlsplit(text)
        if parts.netloc.lower() != "totp":
            raise ValueError("Only time-based two-factor codes are supported")
        values = {name: found[0] for name, found in parse_qs(parts.query).items()}
        text = unquote(values.get("secret", ""))
        try:
            digits, period = int(values.get("digits", 6)), int(values.get("period", 30))
        except ValueError:
            raise ValueError("This is not a two-factor secret") from None
        algorithm = values.get("algorithm", "SHA1").upper()
    text = re.sub(r"[\s-]", "", text).upper().rstrip("=")
    if not re.fullmatch(r"[A-Z2-7]{16,256}", text) or digits not in (6, 7, 8) or not 15 <= period <= 300 or algorithm not in _HASHES:
        raise ValueError("This is not a two-factor secret")
    try:
        return base64.b32decode(text + "=" * (-len(text) % 8)), digits, period, _HASHES[algorithm]
    except binascii.Error:
        raise ValueError("This is not a two-factor secret") from None


def is_secret(secret: str) -> bool:
    try:
        _parse(secret)
        return True
    except ValueError:
        return False


def code(secret: str, now: float | None = None) -> Tuple[str, int]:
    """The code and for how many seconds it stays."""
    key, digits, period, algorithm = _parse(secret)
    moment = time.time() if now is None else now
    mark = hmac.new(key, struct.pack(">Q", int(moment // period)), algorithm).digest()
    place = mark[-1] & 15
    number = (struct.unpack(">I", mark[place:place + 4])[0] & 0x7FFFFFFF) % 10 ** digits
    return str(number).zfill(digits), int(period - moment % period) or 1


def find(variables: Mapping[str, Any]) -> Tuple[str, str]:
    """Name and value of the secret among the variables of a profile; empty when there is none."""
    names = {str(name).lower(): name for name in variables}
    for key in KEYS:
        if key in names and is_secret(str(variables[names[key]] or "")):
            return str(names[key]), str(variables[names[key]])
    return "", ""


def variables_of(account: Mapping[str, Any]) -> Dict[str, Any]:
    """Own profiles keep variables in extra_fields, profiles of a team in the settings from the server."""
    server = account.get("_server_profile")
    for value in (account.get("extra_fields"), ((server or {}).get("settings") or {}).get("variables") if isinstance(server, Mapping) else None, account.get("variables")):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                continue
        if isinstance(value, Mapping) and value:
            return dict(value)
    return {str(key): value for key, value in account.items() if str(key).lower() in KEYS}
