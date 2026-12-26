"""The history tells what changed and never holds a password."""
import json

import pytest

from app.storage import db, profile_history as H
from app.ui.bridge.history import rows_of

BEFORE = {"name": "Shop", "stage": "eu", "_browser_engine": "camoufox", "proxy_scheme": "socks5", "proxy_host": "10.0.0.1", "proxy_port": 1080, "proxy_user": "anna", "proxy_password": "SECRET1",
          "extra_fields": {"password": "SECRET2", "email": "a@b.c"}, "camoufox_settings": {"locale": "de-DE"}}


def test_changes_without_secrets():
    after = {**BEFORE, "stage": "us", "proxy_host": "10.0.0.2", "proxy_password": "SECRET3", "extra_fields": {"password": "SECRET4", "email": "a@b.c"}, "camoufox_settings": {"locale": "", "extra_http_headers": {"a": "SECRET5"}}}
    found = dict(H.changes(BEFORE, after))
    assert found["proxy"] == {"before": "socks5://anna@10.0.0.1:1080", "after": "socks5://anna@10.0.0.2:1080"} and found["tag"] == {"before": "eu", "after": "us"}
    assert found["settings"]["names"] == ["extra_http_headers", "locale"] and found["variables"]["names"] == ["password"] and set(found) == {"proxy", "tag", "settings", "variables"}
    assert "SECRET" not in json.dumps(found)
    assert H.changes(BEFORE, {**BEFORE, "proxy_password": "SECRET9"}) == [("proxy_password", {})]
    assert H.changes(BEFORE, {**BEFORE, "health_check": {"ok": True}, "camoufox_settings": '{"locale": "de-DE"}'}) == []


def test_it_follows_the_profile(tmp_path, monkeypatch):
    rows = [dict(BEFORE)]
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path)
    monkeypatch.setattr(db, "_load_accounts_raw", lambda **_: rows)
    monkeypatch.setattr(db, "_save_accounts_raw", lambda _: None)
    db.db_update_account("Shop", {"stage": "us"})
    db.db_update_account("Shop", {"health_check": {"ok": True}})
    db.db_update_account("Shop", {"name": "Market"})
    assert [event["kind"] for event in H.read(db.profile_dir_for_email("Market"))] == ["tag", "name"] and not db.profile_dir_for_email("Shop").exists()


def test_addresses_and_time(tmp_path, monkeypatch):
    clock = iter(range(1000, 9000, 100))
    monkeypatch.setattr(H.time, "time", lambda: next(clock))
    for seen in ("PL · 203.0.113.2", "PL · 203.0.113.2", "", "DE"):
        H.write(tmp_path, "open", exit=seen, proxy=bool(seen), by="person")
        H.write(tmp_path, "close", seconds=90)
    H.write(tmp_path, "exit", exit="PL · 2001:db8::1")
    with (tmp_path / H.FILE).open("a", encoding="utf-8") as stream:
        stream.write("damaged\n[]\n{}\n")
    events = H.read(tmp_path)
    assert H.summary(events) == {"openings": 4, "seconds": 360} and {ip: row["times"] for ip, row in H.addresses(events).items()} == {"203.0.113.2": 2, "2001:db8::1": 1}
    rows = rows_of(events)
    assert (rows[0]["title"], rows[0]["after"]) == ("IP changed", "PL · 2001:db8::1") and [row["after"] for row in rows if row["title"] == "Opened"] == ["DE", "Without a proxy", "PL · 203.0.113.2", "PL · 203.0.113.2"]
    assert [row["seconds"] for row in rows if row["title"] == "Closed"] == [90] * 4 and rows[0]["seconds"] == -1


def test_it_does_not_grow_forever_and_never_stops_a_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "TRIM_AT", 5000)
    monkeypatch.setattr(H, "KEEP", 20)
    for number in range(200):
        H.write(tmp_path, "tag", before="", after=str(number))
    events = H.read(tmp_path)
    assert 20 <= len(events) < 120 and events[-1]["after"] == "199"
    (tmp_path / "file").write_text("x", encoding="utf-8")
    H.write(tmp_path / "file" / "inside", "open")
    assert H.read(tmp_path / "nothing") == []


@pytest.mark.parametrize("text, expected", [("PL · 203.0.113.2", "203.0.113.2"), ("PL", ""), ("", ""), ("2001:db8::1", "2001:db8::1")])
def test_an_address(text, expected):
    assert H.address(text) == expected


def test_addresses_of_several_profiles(tmp_path, monkeypatch):
    reads, real = [], H.read
    monkeypatch.setattr(H, "read", lambda folder: reads.append(folder) or real(folder))
    for name, ip in (("A", "203.0.113.2"), ("B", "203.0.113.2"), ("C", "203.0.113.2"), ("C", "203.0.113.9"), ("D", "203.0.113.9"), ("E", "198.51.100.1")):
        H.write(tmp_path / name, "open", exit="PL \u00b7 " + ip)
    folders = {name: tmp_path / name for name in "ABCDEX"}
    found = H.shared(folders, 0)
    assert [(row["ip"], sorted(row["names"])) for row in found] == [("203.0.113.2", ["A", "B", "C"]), ("203.0.113.9", ["C", "D"])]
    assert len(reads) == 5 and H.shared(folders, 0) == found and len(reads) == 5  # unchanged files are not read again
    H.write(tmp_path / "E", "open", exit="PL \u00b7 203.0.113.9")
    assert len(H.shared(folders, 0)[1]["names"]) == 3 and len(reads) == 6 and H.shared(folders, 2 ** 40) == []
