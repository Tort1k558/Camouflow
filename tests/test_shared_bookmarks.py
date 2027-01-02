"""Shared bookmarks come once, do not touch those of a person, and a strange file stays as it was."""
import json
import sqlite3

import pytest

from app.core import shared_bookmarks as B

MAIL, SHOP = ("Mail", "https://mail.test"), ("shop.test", "https://shop.test/a")


def test_the_list():
    assert B.parse("Mail::mail.test\n\nhttps://www.shop.test/a\nMail 2::mail.test") == [MAIL, ("shop.test", "https://www.shop.test/a")]
    assert B.parse(B.text_of([MAIL, SHOP])) == [MAIL, SHOP]
    for wrong in ("ok.test\nhello", "ok.test\nName::javascript:alert(1)", "ok.test\nName::"):
        with pytest.raises(ValueError, match="line 2"):
            B.parse(wrong)


def bar(folder):
    return [(row["name"], row["url"]) for row in json.loads((folder / "Default/Bookmarks").read_text(encoding="utf-8"))["roots"]["bookmark_bar"]["children"]]


def test_chromium(tmp_path):
    assert B.add("cloakbrowser", tmp_path, tmp_path, [MAIL]) == 1 and bar(tmp_path) == [("Mail", "https://mail.test/")]
    assert json.loads((tmp_path / "Default/Preferences").read_text(encoding="utf-8")) == {"bookmark_bar": {"show_on_all_tabs": True}}
    data = json.loads((tmp_path / "Default/Bookmarks").read_text(encoding="utf-8"))
    data["roots"]["bookmark_bar"]["children"] = []  # a person deletes it, adds an own one and hides the bar
    data["roots"]["other"]["children"] = [{"id": "77", "name": "Mine", "type": "url", "url": SHOP[1]}]
    (tmp_path / "Default/Bookmarks").write_text(json.dumps({**data, "checksum": "old"}), encoding="utf-8")
    (tmp_path / "Default/Preferences").write_text('{"bookmark_bar": {"show_on_all_tabs": false}, "a": 1}', encoding="utf-8")
    assert B.add("cloakbrowser", tmp_path, tmp_path, [MAIL, SHOP, ("New", "https://new.test/")]) == 2
    assert bar(tmp_path) == [("New", "https://new.test/")]
    kept = json.loads((tmp_path / "Default/Bookmarks").read_text(encoding="utf-8"))
    assert kept["roots"]["other"]["children"][0]["name"] == "Mine" and "checksum" not in kept and kept["roots"]["bookmark_bar"]["children"][0]["id"] == "78"
    assert json.loads((tmp_path / "Default/Preferences").read_text(encoding="utf-8")) == {"bookmark_bar": {"show_on_all_tabs": False}, "a": 1}


def test_glint_waits_for_its_first_start(tmp_path):
    assert B.add("native", tmp_path, tmp_path, [MAIL]) == 0 and not list(tmp_path.iterdir())
    (tmp_path / "Last Version").touch()
    assert B.add("native", tmp_path, tmp_path, [MAIL]) == 1


@pytest.mark.parametrize("text", ["{", "[]", '{"roots": {}}'])
def test_a_strange_file_is_left_alone(tmp_path, text):
    (tmp_path / "Default").mkdir()
    (tmp_path / "Default/Bookmarks").write_text(text, encoding="utf-8")
    assert B.add("cloakbrowser", tmp_path, tmp_path, [MAIL]) == 0
    assert (tmp_path / "Default/Bookmarks").read_text(encoding="utf-8") == text and [path.name for path in tmp_path.rglob("*")] == ["Default", "Bookmarks"]


def places(folder):
    base = sqlite3.connect(folder / "places.sqlite")
    base.executescript("""CREATE TABLE moz_origins (id INTEGER PRIMARY KEY, prefix TEXT, host TEXT, frecency INTEGER, UNIQUE (prefix, host));
        CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, title TEXT, rev_host TEXT, hidden INTEGER, guid TEXT, url_hash INTEGER, origin_id INTEGER, frecency INTEGER, recalc_frecency INTEGER, foreign_count INTEGER DEFAULT 0);
        CREATE TABLE moz_bookmarks (id INTEGER PRIMARY KEY, type INTEGER, fk INTEGER, parent INTEGER, position INTEGER, title TEXT, dateAdded INTEGER, lastModified INTEGER, guid TEXT, syncStatus INTEGER, syncChangeCounter INTEGER);
        INSERT INTO moz_bookmarks (id, type, parent, position, guid) VALUES (3, 2, 1, 1, 'toolbar_____');""")
    base.commit()
    return base


def test_firefox(tmp_path):
    assert B.add("camoufox", tmp_path, tmp_path, [MAIL]) == 0  # no first start yet
    base = places(tmp_path)
    assert B.add("camoufox", tmp_path, tmp_path, [MAIL, SHOP]) == 2 and B.add("camoufox", tmp_path, tmp_path, [MAIL, SHOP]) == 0
    rows = base.execute("SELECT b.title, p.url, p.rev_host, p.foreign_count, b.position FROM moz_bookmarks b JOIN moz_places p ON p.id = b.fk ORDER BY b.position").fetchall()
    assert rows == [("Mail", "https://mail.test/", "tset.liam.", 1, 0), ("shop.test", "https://shop.test/a", "tset.pohs.", 1, 1)]


def test_a_busy_or_other_database_is_left_alone(tmp_path):
    base = places(tmp_path)
    base.execute("DROP TABLE moz_origins")
    base.commit()
    assert B.add("camoufox", tmp_path, tmp_path, [MAIL]) == 0 and base.execute("SELECT count(*) FROM moz_places").fetchone() == (0,)
    assert not (tmp_path / B.MARK).exists()


def test_a_new_glint_profile_has_them_at_once(tmp_path):
    place, root = tmp_path / "native", tmp_path
    assert B.add_before_first_start(place, root, [MAIL], (159, 0, 8154, 113)) == 1
    assert (place / "Last Version").read_text(encoding="utf-8") == "159.0.8154.113" and (place / "camouflow-native.json").is_file() and (place / "Default/Bookmarks").is_file()
    assert not (place / "Default/Preferences").exists()  # the browser makes its own
    (place / "Default/Preferences").write_text('{"own": 1}', encoding="utf-8")
    assert B.add("native", place, root, [MAIL]) == 0  # once only
    assert json.loads((place / "Default/Preferences").read_text(encoding="utf-8")) == {"own": 1, "bookmark_bar": {"show_on_all_tabs": True}} and not (place / B.FIRST).exists()
    assert B.add_before_first_start(place, root, [MAIL], (159, 0, 8154, 113)) == 0


@pytest.mark.parametrize("name", ["Default", "Local State", "strange.txt"])
def test_a_folder_with_data_is_left_alone(tmp_path, name):
    place = tmp_path / "native"
    (place / name).mkdir(parents=True)
    assert B.add_before_first_start(place, tmp_path, [MAIL], (159, 0, 0, 1)) == 0 and [path.name for path in place.iterdir()] == [name]
    assert B.add_before_first_start(tmp_path / "none", tmp_path, [], (159, 0, 0, 1)) == 0 and not (tmp_path / "none").exists()
