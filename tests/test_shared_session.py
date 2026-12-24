import json
import zlib
from dataclasses import replace

import pytest

from app.services import shared_session as s

NOW = 1_800_000_000.0
PLACE = s.Place("team", "profile", "camoufox", 3)
COOKIE = {"name": "sid", "value": "секрет-session", "domain": ".shop.example", "path": "/", "expires": NOW + 100, "httpOnly": True, "secure": True, "sameSite": "Lax"}


def test_the_key_survives_being_sent_and_retyped():
    text = s.new_team_key()
    key = s.parse_team_key(text)
    assert len(key) == 32 and s.parse_team_key("  " + text.lower().replace("-", " ") + "\n") == key
    assert s.new_team_key() != text and s.key_id(key) == s.key_id(key) and len(s.key_id(key)) == 16


@pytest.mark.parametrize("change", ["", "hello", "CFTEAM-AAAA", None])
def test_wrong_text_is_not_a_key(change):
    with pytest.raises(s.SharedSessionError):
        s.parse_team_key(change)


def test_every_single_typing_mistake_is_noticed():
    text = s.new_team_key()
    for i in range(len("CFTEAM-"), len(text)):
        if text[i] == "-":
            continue
        wrong = text[:i] + ("B" if text[i] != "B" else "C") + text[i + 1:]
        with pytest.raises(s.SharedSessionError):
            s.parse_team_key(wrong)


def test_cookies_travel_and_the_server_sees_nothing():
    key = s.parse_team_key(s.new_team_key())
    first, second = (s.seal(key, PLACE, [COOKIE], NOW) for _ in range(2))
    assert s.unseal(key, PLACE, first, NOW) == [COOKIE]
    assert first != second
    for secret in (b"sid", b"shop.example", "секрет".encode(), key):
        assert secret not in first


@pytest.mark.parametrize("other", [{"team_id": "x"}, {"profile_id": "x"}, {"engine": "cloakbrowser"}, {"revision": 2}, {"revision": 4}])
def test_a_session_cannot_be_moved_or_replayed(other):
    key = s.parse_team_key(s.new_team_key())
    sealed = s.seal(key, PLACE, [COOKIE], NOW)
    with pytest.raises(s.SharedSessionError, match="does not open"):
        s.unseal(key, replace(PLACE, **other), sealed, NOW)


def test_another_key_and_any_changed_byte_do_not_open():
    key = s.parse_team_key(s.new_team_key())
    sealed = s.seal(key, PLACE, [COOKIE], NOW)
    with pytest.raises(s.SharedSessionError):
        s.unseal(s.parse_team_key(s.new_team_key()), PLACE, sealed, NOW)
    for i in range(len(sealed)):
        with pytest.raises(s.SharedSessionError):
            s.unseal(key, PLACE, sealed[:i] + bytes([sealed[i] ^ 1]) + sealed[i + 1:], NOW)
    for broken in (b"", sealed[:30], sealed + b"x", "text", None):
        with pytest.raises(s.SharedSessionError):
            s.unseal(key, PLACE, broken, NOW)


def forged(key, plain):
    """Made by a teammate who has the key but not our program."""
    nonce = b"n" * s.NONCE_BYTES
    return s.MAGIC + nonce + s._cipher(key, PLACE).encrypt(nonce, zlib.compress(plain), s.MAGIC + PLACE.label())


def test_a_holder_of_the_key_cannot_crash_or_flood_the_program(monkeypatch):
    key = s.parse_team_key(s.new_team_key())
    for plain in (b"[]", b"{}", b"\xff", b'{"cookies": 5}', b"null"):
        with pytest.raises(s.SharedSessionError):
            s.unseal(key, PLACE, forged(key, plain), NOW)
    with pytest.raises(s.SharedSessionError, match="too large"):
        s.unseal(key, PLACE, forged(key, b" " * (s.MAX_PLAIN_BYTES + 1)), NOW)
    odd = [{"name": "a", "value": "1", "domain": "d", "evil": "x", "secure": "yes", "expires": True}, {"name": 1}, "x", None, {**COOKIE, "expires": NOW - 1}]
    assert s.unseal(key, PLACE, forged(key, json.dumps({"cookies": odd}).encode()), NOW) == [{"name": "a", "value": "1", "domain": "d"}]


def test_limits_are_said_in_words(monkeypatch):
    key = s.parse_team_key(s.new_team_key())
    with pytest.raises(s.SharedSessionError, match="too many"):
        s.seal(key, PLACE, [COOKIE] * (s.MAX_COOKIES + 1), NOW)
    monkeypatch.setattr(s, "MAX_PLAIN_BYTES", 50)
    with pytest.raises(s.SharedSessionError, match="too large"):
        s.seal(key, PLACE, [COOKIE], NOW)
    for place in (replace(PLACE, team_id=""), replace(PLACE, revision=0), replace(PLACE, revision=True)):
        with pytest.raises(s.SharedSessionError):
            s.seal(key, place, [COOKIE], NOW)


def test_the_last_person_to_work_wins():
    # Anna works, Ivan takes hers and works, Anna gets his.
    assert s.on_open(s.Local(0), 0) == "keep" and s.on_close(s.Local(0), 0) == 1
    assert s.on_open(s.Local(0), 1) == "take" and s.on_close(s.Local(1), 1) == 2
    assert s.on_open(s.Local(1), 2) == "take"
    # Anna's sending failed; nobody worked since: hers are sent. Ivan worked since: his stay.
    assert s.on_open(s.Local(2, unsent=True), 2) == "keep" and s.on_close(s.Local(2, unsent=True), 2) == 3
    assert s.on_open(s.Local(2, unsent=True), 3) == "take" and s.on_close(s.Local(2, unsent=True), 3) is None


def test_after_a_new_key_nobody_brings_back_older_cookies():
    # The server forgot the bytes at revision 5. Ivan (had 2) works and sends 6; Anna (had 5) must take his.
    assert s.on_open(s.Local(2), 5, False) == "keep" and s.on_close(s.Local(2), 5, False) == 6
    assert s.on_open(s.Local(5), 6, True) == "take"
