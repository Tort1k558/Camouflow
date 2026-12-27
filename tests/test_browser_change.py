"""A used profile goes to another browser with its sign-ins and tabs."""
import pytest

from app.core import session_snapshot
from app.services import browser_change
from app.services.team_sessions import browser_directory
from app.storage import db

COOKIE = {"name": "sid", "value": "1", "domain": "shop.test", "path": "/", "expires": -1, "httpOnly": True, "secure": False, "sameSite": "None"}


@pytest.fixture
def profile(tmp_path, monkeypatch):
    rows = [{"name": "A", "_browser_engine": "camoufox", "camoufox_settings": {"locale": "pl-PL", "timezone": "Europe/Warsaw"}}]
    monkeypatch.setattr(db, "db_get_accounts", lambda: rows)
    monkeypatch.setattr(db, "db_change_accounts", lambda changes: rows[0].update(changes["A"]))
    monkeypatch.setattr(browser_change, "browser_directory", lambda name, engine, scope: tmp_path / engine)
    monkeypatch.setattr(db, "browser_settings_key", lambda engine: f"{engine}_settings")
    return rows[0], tmp_path


def test_sign_ins_tabs_and_language_go_along_and_back(profile):
    account, root = profile
    old = root / "camoufox"
    old.mkdir()
    (old / "cookies.sqlite").touch()
    session_snapshot.write_snapshot(old, ["https://shop.test/"], [COOKIE])
    assert browser_change.change(["A"], "native") == {"done": ["A"], "unready": []}
    moved = session_snapshot.read_snapshot(root / "native")
    assert moved["tabs"] == ["https://shop.test/"] and moved["apply"] == "replace"
    assert moved["cookies"][0]["value"] == "1" and "sameSite" not in moved["cookies"][0]
    assert account["_browser_engine"] == "native" and account["native_settings"]["locale"] == "pl-PL"
    assert (old / "cookies.sqlite").exists() and browser_change.previous("A", "native") == "camoufox"
    assert browser_change.change(["A"], "native") == {"done": [], "unready": []}
    assert browser_change.change(["A"], "camoufox")["done"] == ["A"]


def test_a_used_profile_without_a_snapshot_is_left_alone(profile):
    account, root = profile
    (root / "camoufox").mkdir()
    (root / "camoufox/cookies.sqlite").touch()
    assert browser_change.change(["A"], "native") == {"done": [], "unready": ["A"]}
    assert account["_browser_engine"] == "camoufox" and not (root / "native").exists()


def test_a_profile_that_was_never_opened_just_changes(profile):
    account, root = profile
    assert browser_change.change(["A"], "native")["done"] == ["A"] and account["_browser_engine"] == "native"
    assert browser_directory
    with pytest.raises(ValueError):
        browser_change.change(["A"], "chrome")


def test_the_own_choice_of_extensions_goes_only_where_it_fits(monkeypatch):
    from app.core import extensions
    monkeypatch.setattr(extensions, "items", lambda: [{"id": "both", "engines": ["camoufox", "native"]}, {"id": "fox", "engines": ["camoufox"]}])
    carried = lambda choice, target=None: browser_change._carried({"camoufox_settings": {"extension_choice": choice}, "native_settings": target or {}}, "camoufox", "native")  # noqa: E731
    assert carried(["both", "fox"]) == {"extension_choice": ["both"]}
    assert carried([]) == {"extension_choice": []}
    assert carried(["fox"]) == {} and carried(None) == {}
    assert carried(["both"], {"extension_choice": []}) == {"extension_choice": []}
