import json

import pytest

from app.ui.bridge.profiles import ProfilesBridge

BASE = {"name": "Shop", "engine": "camoufox"}


@pytest.mark.parametrize("change", [
    {}, {"proxy": "10.0.0.1:1080"}, {"proxy": "10.0.0.1:1080:user:password"}, {"proxy": "socks5://user:p%40ss@host.example:1080"},
    {"locale": "pl-PL"}, {"locale": "de"}, {"locale": "zh-Hant-TW"}, {"timezone": "Europe/Warsaw"}, {"timezone": "UTC"}, {"timezone": "\u041c\u043e\u0441\u043a\u0432\u0430"}, {"locale": "Polish"}, {"locale": "pl_PL"},
    {"hardware_concurrency": "8"}, {"pool": "Main", "proxy": "value resolved from the pool"},
])
def test_valid_forms(change):
    assert ProfilesBridge._form_error({**BASE, **change}) == ""


@pytest.mark.parametrize("change,problem", [
    ({"name": "  "}, "name"), ({"proxy": "hello"}, "proxy"), ({"locale": "my own"}, "Language"),
    ({"timezone": "Mars/Base"}, "time zone"), ({"timezone": "UTC+3"}, "time zone"),
    ({"hardware_concurrency": "0"}, "cores"), ({"hardware_concurrency": "many"}, "cores"), ({"hardware_concurrency": "500"}, "cores"),
])
def test_problems_are_explained(change, problem):
    assert problem in ProfilesBridge._form_error({**BASE, **change})


@pytest.mark.parametrize("payload", ["", "[]", "null", "{"])
def test_broken_payload_is_reported(payload):
    class Bridge:
        _form_error = staticmethod(ProfilesBridge._form_error)

    assert ProfilesBridge.profileFormError(Bridge(), payload)
    assert ProfilesBridge.profileFormError(Bridge(), json.dumps(BASE)) == ""
