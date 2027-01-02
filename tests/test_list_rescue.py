"""A damaged list of profiles comes back from its own lines, the copy, and the folders."""
import json

import pytest

from app.storage import files_care, list_rescue
from app.storage import db


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "SETTINGS_DIR", tmp_path / "settings")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    (tmp_path / "settings").mkdir()
    return tmp_path


def folder(place, name, engine="native"):
    target = place / "profiles" / db._short_profile_folder(name)
    (target / engine if engine != "camoufox" else target).mkdir(parents=True)
    (target / engine / "Local State" if engine != "camoufox" else target / "prefs.js").write_text("x", encoding="utf-8")


def rows(place):
    return {row["name"]: row for row in json.loads((place / "settings" / "accounts.json").read_text(encoding="utf-8"))}


def row(name, **more):
    return {"name": name, "_browser_engine": "native", "proxy_host": "203.0.113.9", **more}


def test_a_file_cut_in_the_middle_gives_all_but_the_cut_one(place):
    text = "[\n" + ",\n".join(json.dumps(row(name), ensure_ascii=False) for name in ("Магазин 1", "Магазин 2", "Магазин 3"))
    (place / "settings" / "accounts.json").write_bytes(text.encode("utf-8")[:-30])
    for name in ("Магазин 1", "Магазин 2", "Магазин 3"):
        folder(place, name)
    (place / "settings" / "run-history.json").write_text(json.dumps({"runs": [{"profile": "Магазин 3"}]}), encoding="utf-8")
    told = files_care.mend()
    found = rows(place)
    assert set(found) == {"Магазин 1", "Магазин 2", "Магазин 3"} and found["Магазин 2"]["proxy_host"] == "203.0.113.9"
    assert not found["Магазин 3"]["proxy_host"] and found["Магазин 3"]["stage"] in list_rescue.TAGS.values()
    assert "Profiles found again: 3" in told and any(text.startswith("Found by their folders only: 1") for text in told) and files_care.ADVICE not in told


def test_zeros_names_from_the_proxies_and_a_folder_without_a_name(place):
    (place / "settings" / "accounts.json").write_bytes(b"\0" * 200)
    for name, engine in (("Shop-1", "camoufox"), ("Лавка", "cloakbrowser"), ("Никто не знает", "native")):
        folder(place, name, engine)
    (place / "profiles" / ".cloud" / "abc").mkdir(parents=True)
    (place / "profiles" / "empty").mkdir()
    pools = json.dumps({"Default": {"proxies": [{"value": "1.2.3.4:80", "assigned_to": "Лавка"}]}}, ensure_ascii=False)
    (place / "settings" / "settings.json").write_text(json.dumps({"proxy_pools": pools}, ensure_ascii=False), encoding="utf-8")
    told = files_care.mend()
    assert {name: item["_browser_engine"] for name, item in rows(place).items()} == {"Shop-1": "camoufox", "Лавка": "cloakbrowser"}
    assert files_care.ADVICE in told and len(list((place / "profiles").iterdir())) == 5


def test_what_was_made_after_the_copy_is_not_lost(place):
    good = place / "settings" / "last-good"
    good.mkdir()
    (good / "accounts.json").write_text("[\n" + json.dumps(row("Old", proxy_host="1.1.1.1")) + "\n]", encoding="utf-8")
    (place / "settings" / "accounts.json").write_text("[\n" + json.dumps(row("Old", proxy_host="2.2.2.2")) + ",\n" + json.dumps(row("New")) + ",\n{", encoding="utf-8")
    files_care.mend()
    found = rows(place)
    assert set(found) == {"Old", "New"} and found["Old"]["proxy_host"] == "2.2.2.2"


def test_nothing_to_bring_back(place):
    (place / "settings" / "accounts.json").write_bytes(b"")
    assert any("starts empty" in text for text in files_care.mend()) and not (place / "settings" / "accounts.json").exists()


@pytest.mark.parametrize("way", ["update", "many"])
def test_a_profile_without_its_proxy_opens_only_after_a_decision(monkeypatch, tmp_path, way):
    import asyncio

    from app.core.browser_interface import BrowserInterface

    monkeypatch.setattr(db, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(db, "PROFILES_DIR", tmp_path / "profiles")
    (tmp_path / "accounts.json").write_text(json.dumps([{"name": "Лавка", db.PROXY_LOST: True}, {"name": "B"}], ensure_ascii=False), encoding="utf-8")
    for engine in ("native", "camoufox", "cloakbrowser"):
        with pytest.raises(RuntimeError, match="lost in a failure"):
            asyncio.run(BrowserInterface("лавка", browser_engine=engine).start())
    db.db_update_account("Лавка", {"stage": "x", "_browser_settings": {}})
    assert db.proxy_was_lost("Лавка") and not db.proxy_was_lost("B")
    decided = {"proxy_host": "", "proxy_port": None}
    db.db_update_account("Лавка", decided) if way == "update" else db.db_change_accounts({"Лавка": decided})
    assert not db.proxy_was_lost("Лавка") and db.PROXY_LOST not in db.db_get_accounts()[0]
