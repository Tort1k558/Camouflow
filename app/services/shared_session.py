"""Sign-ins that travel with a team profile, unreadable for the server.

The team key is made in the app and passed between people outside CamouFlow. The server
stores only sealed bytes, the key's fingerprint and a revision number. Sealed bytes are
bound to their team, profile, browser and revision: moved, swapped or replayed as another
revision, they do not open.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import zlib
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"CFSHARE1"
NONCE_BYTES = 12
KEY_BYTES = 32
KEY_PREFIX = "CFTEAM"
MAX_COOKIES = 5000
MAX_PLAIN_BYTES = 8 * 1024 * 1024
MAX_SEALED_BYTES = 2 * 1024 * 1024
_FIELDS = {"name": str, "value": str, "domain": str, "path": str, "expires": (int, float), "httpOnly": bool, "secure": bool, "sameSite": str, "partitionKey": str}


class SharedSessionError(ValueError):
    """A message that can be shown to the person."""


# ── team key ──

def new_team_key() -> str:
    """A key as text: easy to send, with a checksum against typing mistakes."""
    return _format(os.urandom(KEY_BYTES))


def _format(raw: bytes) -> str:
    text = base64.b32encode(raw + hashlib.sha256(b"camouflow key check" + raw).digest()[:3]).decode("ascii").rstrip("=")
    return "-".join([KEY_PREFIX, *(text[i:i + 7] for i in range(0, len(text), 7))])


def parse_team_key(text: str) -> bytes:
    compact = "".join(str(text or "").upper().split()).replace("-", "")
    if not compact.startswith(KEY_PREFIX):
        raise SharedSessionError("This is not a CamouFlow team key")
    body = compact[len(KEY_PREFIX):]
    try:
        raw = base64.b32decode(body + "=" * (-len(body) % 8))
    except ValueError:
        raise SharedSessionError("The team key has a typing mistake") from None
    key = raw[:KEY_BYTES]
    if len(raw) != KEY_BYTES + 3 or not hmac.compare_digest(_format(key).replace("-", ""), compact):
        raise SharedSessionError("The team key has a typing mistake")
    return key


def key_id(key: bytes) -> str:
    """Tells keys apart without revealing them: the key is random, so its hash cannot be guessed."""
    return hashlib.sha256(b"camouflow key id" + key).hexdigest()[:16]


# ── sealing ──

@dataclass(frozen=True)
class Place:
    team_id: str
    profile_id: str
    engine: str
    revision: int

    def label(self) -> bytes:
        if not (self.team_id and self.profile_id and self.engine) or type(self.revision) is not int or self.revision < 1:
            raise SharedSessionError("Incomplete session address")
        return json.dumps([self.team_id, self.profile_id, self.engine, self.revision], separators=(",", ":")).encode("utf-8")


def _cipher(key: bytes, place: Place) -> AESGCM:
    # Every profile gets its own key, so random nonces are never shared by the whole team.
    info = json.dumps(["camouflow shared session", place.team_id, place.profile_id]).encode("utf-8")
    return AESGCM(HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=info).derive(key))


def clean_cookies(cookies: Iterable[Any], now: float) -> list[dict]:
    """Known fields of the right type only; expired cookies stay behind."""
    result = []
    for cookie in cookies:
        if not isinstance(cookie, dict):
            continue
        row = {}
        for name, kind in _FIELDS.items():
            value = cookie.get(name)
            if value is not None and isinstance(value, kind) and not (kind != bool and isinstance(value, bool)):
                row[name] = value
        if not row.get("name") or not row.get("domain") or "value" not in row:
            continue
        expires = row.get("expires", -1)
        if expires != -1 and expires <= now:
            continue
        result.append(row)
    if len(result) > MAX_COOKIES:
        raise SharedSessionError("This profile has too many cookies to share")
    return result


def seal(key: bytes, place: Place, cookies: Iterable[Any], now: float, device: Optional[dict] = None) -> bytes:
    """`device` is what sites see of the computer. Programs that do not know it read the cookies only."""
    plain = json.dumps({"cookies": clean_cookies(cookies, now), **({"device": device} if device else {})}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(plain) > MAX_PLAIN_BYTES:
        raise SharedSessionError("The cookies of this profile are too large to share")
    nonce = os.urandom(NONCE_BYTES)
    sealed = MAGIC + nonce + _cipher(key, place).encrypt(nonce, zlib.compress(plain, 6), MAGIC + place.label())
    if len(sealed) > MAX_SEALED_BYTES:
        raise SharedSessionError("The cookies of this profile are too large to share")
    return sealed


def unseal(key: bytes, place: Place, sealed: bytes, now: float) -> list[dict]:
    return unseal_all(key, place, sealed, now)[0]


def unseal_all(key: bytes, place: Place, sealed: bytes, now: float) -> tuple[list[dict], Optional[dict]]:
    if not isinstance(sealed, bytes) or len(sealed) > MAX_SEALED_BYTES or len(sealed) < len(MAGIC) + NONCE_BYTES + 16 or sealed[:len(MAGIC)] != MAGIC:
        raise SharedSessionError("The shared session is damaged or was made by a newer version")
    nonce, body = sealed[len(MAGIC):len(MAGIC) + NONCE_BYTES], sealed[len(MAGIC) + NONCE_BYTES:]
    try:
        packed = _cipher(key, place).decrypt(nonce, body, MAGIC + place.label())
    except InvalidTag:
        raise SharedSessionError("The shared session does not open with this team key") from None
    unpack = zlib.decompressobj()
    try:
        plain = unpack.decompress(packed, MAX_PLAIN_BYTES)
        if unpack.unconsumed_tail or not unpack.eof:
            raise SharedSessionError("The shared session is too large")
        content = json.loads(plain.decode("utf-8"))
        cookies, device = content["cookies"], content.get("device")
    except (zlib.error, ValueError, KeyError, TypeError, AttributeError) as exc:
        if isinstance(exc, SharedSessionError):
            raise
        raise SharedSessionError("The shared session is damaged") from None
    if not isinstance(cookies, list):
        raise SharedSessionError("The shared session is damaged")
    return clean_cookies(cookies, now), device if isinstance(device, dict) else None


# ── what to do when a profile opens and closes ──

@dataclass(frozen=True)
class Local:
    """What this computer knows: the revision it last had, and whether its own changes were sent."""
    revision: int = 0
    unsent: bool = False


def on_open(local: Local, server_revision: int, server_has_data: bool = True) -> str:
    """`take` the server's session, `keep` ours. The lock lets one person in, so a higher revision is later work."""
    return "take" if server_has_data and server_revision > local.revision else "keep"


def on_close(local: Local, server_revision: int, server_has_data: bool = True) -> Optional[int]:
    """The revision to send ours as, or None when someone has worked after us and theirs must stay.

    A cleared session (new team key) keeps its revision but has nothing to protect.
    """
    if server_has_data and server_revision > local.revision:
        return None
    return max(local.revision, server_revision) + 1
