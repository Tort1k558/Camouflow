import json
import zipfile
from pathlib import Path

import pytest

from app.services import diagnostics


@pytest.mark.parametrize("line,secret", [
    ("connect socks5://alice:s3cr3t@proxy.example.net:1080 failed", "s3cr3t"),
    ("proxy 203.0.113.7:8080:alice:s3cr3t rejected", "s3cr3t"),
    ("proxy alice:s3cr3t@gate.example.net:8000 rejected", "s3cr3t"),
    ("Authorization: Bearer abcDEF123.456-xyz", "abcDEF123"),
    ("token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U ok", "eyJhbGci"),
    ("provider key sk-proj_abcdefghijklmnop1234 loaded", "abcdefghijklmnop"),
    ('saved {"api_key": "plain-value-123", "model": "m"}', "plain-value-123"),
    ("password=hunter2&next=1", "hunter2"),
    ("login as person.name+tag@example.org done", "person.name"),
    ("exit address 198.51.100.24 country DE", "198.51.100.24"),
])
def test_redaction_removes_credentials_and_identifiers(line, secret):
    cleaned = diagnostics.redact(line)
    assert secret not in cleaned and cleaned != line


def test_redaction_keeps_useful_context_and_hides_the_user_folder(monkeypatch):
    monkeypatch.setattr(diagnostics.Path, "home", staticmethod(lambda: Path(r"C:\Users\Ivan Petrov")))
    monkeypatch.setenv("USERNAME", "Ivan Petrov")
    cleaned = diagnostics.redact(r"2026-12-13 10:00:00 ERROR Camoufox is not installed at C:\Users\Ivan Petrov\AppData\Local\camoufox step 3 failed")
    assert "Ivan" not in cleaned and "Petrov" not in cleaned
    assert "ERROR Camoufox is not installed at <home>\\AppData\\Local\\camoufox step 3 failed" in cleaned
    assert diagnostics.redact("proxy gate.example.net:8000 timed out after 15000 ms") == "proxy gate.example.net:8000 timed out after 15000 ms"


@pytest.fixture
def workspace(monkeypatch, tmp_path):
    from app.storage import db

    monkeypatch.setattr(db, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(db, "db_get_accounts", lambda: [
        {"name": "secret-profile-name", "browser_engine": "camoufox", "proxy_host": "h.example.net", "proxy_password": "proxy-pw-value", "variables": {"password": "pw-in-profile"}},
        {"name": "other", "browser_engine": "cloakbrowser"}])
    monkeypatch.setattr(db, "db_get_scenarios", lambda: [object(), object(), object()])
    settings = {"ai_api_key": "sk-live_settingskey123456", "ai_enabled": "true"}
    monkeypatch.setattr(db, "db_get_setting", lambda key: settings.get(key, ""))
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "proxy.log").write_text(
        "\n".join(f"old line {i}" for i in range(diagnostics.MAX_LOG_LINES)) + "\nlast socks5://bob:topsecret@10.0.0.5:1080\n", encoding="utf-8")
    return tmp_path


def test_archive_contains_only_the_report_and_redacted_logs(workspace):
    target = diagnostics.export_diagnostics(workspace / "out" / "support", "10:00 INFO started\n10:01 ERROR login user@example.com failed")
    assert target.name == "support.zip" and not list(target.parent.glob("*.part"))
    with zipfile.ZipFile(target) as archive:
        assert sorted(archive.namelist()) == ["README.txt", "app.log", "proxy.log", "report.json"]
        content = {name: archive.read(name).decode("utf-8") for name in archive.namelist()}
    everything = "\n".join(content.values())
    for secret in ("topsecret", "proxy-pw-value", "h.example.net", "settingskey", "pw-in-profile", "secret-profile-name", "user@example.com", "10.0.0.5"):
        assert secret not in everything
    report = json.loads(content["report.json"])
    assert report["workspace"] == {"profiles": 2, "profiles_by_engine": {"camoufox": 1, "cloakbrowser": 1},
                                   "profiles_with_proxy": 1, "scenarios": 3, "ai_enabled": True, "ai_key_set": True}
    assert report["app_version"] and set(report["packages"]) == set(diagnostics.PACKAGES)
    assert content["proxy.log"].splitlines()[-1] == "last socks5://<credentials>@<ip>:1080"
    assert len(content["proxy.log"].splitlines()) == diagnostics.MAX_LOG_LINES and "old line 0\n" not in content["proxy.log"]
    assert "ERROR login <email> failed" in content["app.log"]


def test_missing_logs_and_failing_storage_still_produce_an_archive(workspace, monkeypatch):
    from app.storage import db

    (workspace / "logs" / "proxy.log").unlink()

    def broken():
        raise OSError("storage unavailable")

    monkeypatch.setattr(db, "db_get_accounts", broken)
    monkeypatch.setattr(db, "db_get_scenarios", broken)
    target = diagnostics.export_diagnostics(workspace / "bundle.zip")
    with zipfile.ZipFile(target) as archive:
        report = json.loads(archive.read("report.json"))
        assert archive.read("proxy.log") == b"" and archive.read("app.log") == b""
    assert report["workspace"]["profiles"] == "error: OSError" and report["workspace"]["scenarios"] == "error: OSError"
