"""Codes agree with RFC 6238; secrets are found where the import of accounts puts them."""
import asyncio
import base64
import json
from types import SimpleNamespace

import pytest

from app.services import two_factor
from app.services.steps.two_factor import TwoFactorSteps
from app.ui.bridge.two_factor import TwoFactorBridge

RFC = base64.b32encode(b"12345678901234567890").decode()


def long(size):
    return base64.b32encode((b"1234567890" * 7)[:size]).decode().rstrip("=")


@pytest.mark.parametrize("now, sha1, sha256, sha512", [(59, "94287082", "46119246", "90693936"), (1111111109, "07081804", "68084774", "25091201"), (1234567890, "89005924", "91819424", "93441116"), (20000000000, "65353130", "77737706", "47863826")])
def test_the_examples_of_the_standard(now, sha1, sha256, sha512):
    for algorithm, size, expected in (("SHA1", 20, sha1), ("SHA256", 32, sha256), ("SHA512", 64, sha512)):
        address = f"otpauth://totp/Shop:anna?secret={long(size)}&digits=8&algorithm={algorithm}&issuer=Shop"
        assert two_factor.code(address, now)[0] == expected
    assert two_factor.code(RFC, now)[0] == sha1[-6:]


def test_spaces_case_and_time_left():
    spaced = " ".join(RFC.lower()[i:i + 4] for i in range(0, len(RFC), 4))
    assert two_factor.code(spaced, 59) == ("287082", 1) and two_factor.code(RFC, 60)[1] == 30


@pytest.mark.parametrize("wrong", ["", "password", "SHORT", "1234567890123456", "https://2fa.example.com/", "otpauth://hotp/x?secret=" + RFC, "otpauth://totp/x?secret=" + RFC + "&digits=99", "otpauth://totp/x"])
def test_other_text_is_not_a_secret(wrong):
    assert not two_factor.is_secret(wrong)


@pytest.mark.parametrize("account", [{"extra_fields": {"email": "a@b.c", "secret_key": RFC}}, {"extra_fields": json.dumps({"TOTP_secret": RFC})}, {"_server_profile": {"settings": {"variables": {"2fa": RFC}}}}, {"name": "x", "secret_key": RFC}])
def test_the_secret_is_found(account):
    assert two_factor.find(two_factor.variables_of(account))[1] == RFC


def test_a_field_with_other_text_is_not_taken():
    assert two_factor.find({"secret_key": "my dog", "password": RFC}) == ("", "")


class Base:
    def _apply_template(self, raw):
        return raw


class Runner(TwoFactorSteps, Base):
    def __init__(self, **variables):
        self.variables = variables


def test_scenarios():
    now = two_factor.code(RFC)[0]
    assert Runner(secret_key=RFC)._apply_template("a {{ 2fa_code }} b") in (f"a {now} b", f"a {two_factor.code(RFC)[0]} b")
    assert Runner(**{"2fa_code": "own"})._apply_template("{{2fa_code}}") == "{{2fa_code}}"  # a variable of the person wins
    assert Runner()._apply_template("2fa_code") == "2fa_code" and Runner()._apply_template(None) is None
    with pytest.raises(ValueError, match="no two-factor secret"):
        Runner(secret_key="?")._apply_template("{{2fa_code}}")


def test_the_field_in_the_settings_edits_only_the_secret():
    bridge = TwoFactorBridge(SimpleNamespace(), SimpleNamespace())
    text = json.dumps({"email": "a@b.c", "totp": RFC})
    other = long(20).replace("G", "H")
    assert bridge.secretIn(text) == RFC and json.loads(bridge.withSecret(text, other)) == {"email": "a@b.c", "totp": other}
    assert json.loads(bridge.withSecret(text, "")) == {"email": "a@b.c"} and json.loads(bridge.withSecret("", RFC)) == {"secret_key": RFC}
    assert json.loads(bridge.withSecret('{"secret_key": "my dog"}', "")) == {"secret_key": "my dog"} and bridge.withSecret("{broken", RFC) == "{broken"


def test_a_code_that_is_about_to_end_is_not_typed(monkeypatch):
    from app.services.steps import two_factor as steps
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    class Typing(TwoFactorSteps):
        variables = {"secret_key": RFC}

    class Last:
        async def _action_type(self, step):
            return "typed"

    class Both(Typing, Last):
        pass
    monkeypatch.setattr(steps.asyncio, "sleep", sleep)
    for left, value, expected in ((3, "{{2fa_code}}", [3.5]), (20, "{{2fa_code}}", []), (3, "hello", [])):
        waited.clear()
        monkeypatch.setattr(steps.two_factor, "code", lambda *_: ("123456", left))
        assert asyncio.run(Both()._action_type({"value": value})) == "typed" and waited == expected


def test_a_viewer_of_a_team_gets_no_code(monkeypatch):
    from app.ui.bridge import two_factor as module
    told = []
    bridge = TwoFactorBridge(SimpleNamespace(notify=told.append), SimpleNamespace(_cached_account=lambda _: {"extra_fields": {"secret_key": RFC}}))
    monkeypatch.setattr(module, "allows", lambda _, role: False)
    bridge.copyCode("Shop")
    assert not bridge.hasSecret("Shop") and len(told) == 1 and "no two-factor secret" in told[0]
