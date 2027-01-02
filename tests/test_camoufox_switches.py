"""What is turned off for Camoufox is turned off in the profile as well, and "Reset defaults" gives the defaults."""
from app.core.camoufox_options import forget_switches


def test_only_the_switches_that_are_off_are_forgotten(tmp_path):
    prefs = tmp_path / "prefs.js"
    prefs.write_bytes(b'// mine\r\nuser_pref("permissions.default.image", 2);\r\nuser_pref("media.peerconnection.enabled", false);\r\nuser_pref("webgl.disabled.more", 1);\r\n')
    assert forget_switches(tmp_path, {"block_webrtc": True})
    assert prefs.read_bytes() == b'// mine\r\nuser_pref("media.peerconnection.enabled", false);\r\nuser_pref("webgl.disabled.more", 1);\r\n'
    assert not forget_switches(tmp_path, {"block_webrtc": True}) and [item.name for item in tmp_path.iterdir()] == ["prefs.js"]
    assert not forget_switches(tmp_path / "new", {})


def test_the_defaults_themselves_are_not_changed(monkeypatch):
    from app.storage import db
    from app.ui.bridge import browser_settings
    from app.ui.bridge.browser_defaults import BrowserDefaultsBridge

    for name in ("db_set_camoufox_defaults", "db_set_cloakbrowser_defaults", "db_set_native_defaults"):
        monkeypatch.setattr(browser_settings, name, lambda settings: None)
    bridge = BrowserDefaultsBridge()
    bridge._engine, bridge._camoufox = "camoufox", dict(db.CAMOUFOX_DEFAULTS)
    bridge.setValue("hardware_concurrency", 12)
    bridge.setValue("user_agent", "Test")
    assert bridge._camoufox["navigator_overrides"] == {"hardwareConcurrency": 12, "userAgent": "Test"}
    assert db.CAMOUFOX_DEFAULTS["navigator_overrides"] == {}
