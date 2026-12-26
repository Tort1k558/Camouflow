"""New CloakBrowser profiles have the languages of Chrome, known ones keep theirs."""
from app.core.browser_interface import BrowserInterface
from app.core.browser_launchers import cloakbrowser_speaks_like_chrome
from app.storage import db


def launched(monkeypatch, tmp_path, **settings):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path)
    return BrowserInterface("p", browser_engine="cloakbrowser", browser_settings={"locale": "de-DE", "timezone": "Europe/Berlin", **settings})._build_cloakbrowser_launch_kwargs()


def test_a_new_profile_and_its_next_starts(tmp_path, monkeypatch):
    for _ in range(2):
        given = launched(monkeypatch, tmp_path)
        assert given["args"][:2] == ["--lang=de-DE", "--accept-lang=de-DE,de,en-US,en"] and "locale" not in given
        (tmp_path / "p/cloakbrowser/Default").mkdir(parents=True, exist_ok=True)


def test_a_profile_that_sites_know(tmp_path, monkeypatch):
    (tmp_path / "p/cloakbrowser/Default").mkdir(parents=True)
    given = launched(monkeypatch, tmp_path)
    assert given["locale"] == "de-DE" and not any("lang=" in argument for argument in given["args"])
    assert not cloakbrowser_speaks_like_chrome(tmp_path / "p")


def test_the_place_of_the_proxy_decides_when_asked_to(tmp_path, monkeypatch):
    assert launched(monkeypatch, tmp_path, geoip=True)["locale"] == "de-DE"
