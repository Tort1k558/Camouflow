"""An archive opens on another computer: the key and the snapshot are protected again for its user."""
import base64
import json
import sys
import zipfile

import pytest

from app.core import session_snapshot
from app.services import portable_session, profile_backup
from app.storage import db

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows data protection")
KEY = bytes(range(32))
COOKIES = [{"name": "sid", "value": "secret", "domain": "shop.test", "path": "/"}]


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    accounts = [{"name": "Shop", "_browser_engine": "cloakbrowser"}]
    monkeypatch.setattr(db, "db_get_accounts", lambda: list(accounts))
    monkeypatch.setattr(db, "db_add_account", accounts.append)
    folder = db.profile_dir_for_email("Shop") / "cloakbrowser"
    folder.mkdir(parents=True)
    protected = base64.b64encode(b"DPAPI" + session_snapshot._dpapi(KEY, True)).decode()
    (folder / "Local State").write_text(json.dumps({"os_crypt": {"encrypted_key": protected, "audit_enabled": True}, "other": "Имя"}, ensure_ascii=False), encoding="utf-8")
    (folder / portable_session.SEARCH_MARK).touch()
    session_snapshot.write_snapshot(folder, ["https://shop.test/"], COOKIES)
    return tmp_path


def key_of(folder):
    state = json.loads((folder / "Local State").read_text(encoding="utf-8"))
    return session_snapshot._dpapi(base64.b64decode(state["os_crypt"]["encrypted_key"])[5:], False), state


def test_everything_protected_moves(profile):
    profile_backup.export_profile("Shop", profile / "a.zip", True, True)
    with zipfile.ZipFile(profile / "a.zip") as archive:  # nothing in it depends on the first computer
        assert json.loads(archive.read("profile.json"))["portable_keys"] == {"browser/cloakbrowser/Local State": base64.b64encode(KEY).decode()}
        assert archive.read("browser/cloakbrowser/" + session_snapshot.FILE_NAME).startswith(session_snapshot._HEADER + b"P")
    folder = profile_backup.restore_profile(profile / "a.zip", "New") / "cloakbrowser"
    key, state = key_of(folder)
    assert key == KEY and state["other"] == "Имя" and state["os_crypt"]["audit_enabled"] is True
    assert (folder / session_snapshot.FILE_NAME).read_bytes().startswith(session_snapshot._HEADER + b"D")
    assert session_snapshot.read_snapshot(folder)["cookies"] == COOKIES and not (folder / portable_session.SEARCH_MARK).exists()


def test_without_sessions_no_key_leaves(profile):
    profile_backup.export_profile("Shop", profile / "a.zip", False, True)
    with zipfile.ZipFile(profile / "a.zip") as archive:
        assert "portable_keys" not in json.loads(archive.read("profile.json")) and base64.b64encode(KEY) not in archive.read("profile.json")


def test_a_key_of_another_user_does_not_stop_the_export(profile):
    path = db.profile_dir_for_email("Shop") / "cloakbrowser/Local State"
    path.write_text(json.dumps({"os_crypt": {"encrypted_key": base64.b64encode(b"DPAPI" + b"x" * 200).decode()}}), encoding="utf-8")
    profile_backup.export_profile("Shop", profile / "a.zip", True, True)
    assert profile_backup.restore_profile(profile / "a.zip", "New").is_dir()


@pytest.mark.parametrize("carried", [{"../outside/Local State": "x"}, {"browser/cloakbrowser/Preferences": "x"}, {"browser/cloakbrowser/Local State": base64.b64encode(b"short").decode()}])
def test_a_forged_archive_writes_nowhere_else(profile, carried):
    root = profile / "stage/browser"
    (root / "cloakbrowser").mkdir(parents=True)
    (root / "cloakbrowser/Local State").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected key"):
        portable_session.protect(root, carried)
    assert (root / "cloakbrowser/Local State").read_text(encoding="utf-8") == "{}"
