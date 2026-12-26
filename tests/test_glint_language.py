"""A new Glint profile without a proxy speaks the language of the computer; profiles that sites know do not change."""
import json

import pytest

from app.core import glint_launch as subject
from app.core.native.configuration import NativeConfiguration


def launched(device, proxied=False, locale="en-US", proxy_locale=""):
    return subject.for_launch(NativeConfiguration(locale=locale), proxied=proxied, headless=False, proxy_locale=proxy_locale, local_timezone="Europe/Samara", device=device).locale


@pytest.fixture
def russian(monkeypatch):
    monkeypatch.setattr(subject, "computer_locale", lambda: "ru-RU")


def test_a_new_profile(tmp_path, russian, monkeypatch):
    device = subject.profile_device(tmp_path, host_threads=16)
    assert device.locale == "ru-RU" and launched(device) == "ru-RU"
    assert launched(device, proxied=True, proxy_locale="pl-PL") == "pl-PL" and launched(device, locale="de-DE") == "de-DE"
    monkeypatch.setattr(subject, "computer_locale", lambda: "fr-FR")  # Windows in another language later
    assert subject.profile_device(tmp_path, host_threads=16) == device


def test_a_profile_of_an_older_version_stays_english(tmp_path, russian):
    device = subject.profile_device(tmp_path, host_threads=16)
    path = tmp_path / subject.DEVICE_FILE
    old = {key: value for key, value in json.loads(path.read_text(encoding="utf-8")).items() if key != "locale"}
    path.write_text(json.dumps(old), encoding="utf-8")
    again = subject.profile_device(tmp_path, host_threads=16)
    assert (again.locale, again.text_gamma, launched(again)) == ("", device.text_gamma, "en-US") and launched(None) == "en-US"


def test_the_name_of_a_language():
    assert subject.computer_locale() == "" or subject._LOCALE.fullmatch(subject.computer_locale())
