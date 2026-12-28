"""Extensions travel with the profiles that use them."""
import json
import zipfile

import pytest

from app.core import extensions
from app.services import extension_move


@pytest.fixture
def computers(tmp_path, monkeypatch):
    place = {"root": tmp_path / "one"}
    monkeypatch.setattr(extensions, "root", lambda: place["root"])
    rows = [{"name": "A", "_browser_engine": "native"}, {"name": "B", "_browser_engine": "native", "native_settings": {"extension_choice": []}}]
    monkeypatch.setattr(extension_move.db, "db_get_accounts", lambda: rows)

    def add(name, key=True):
        package = tmp_path / f"{name}.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"manifest_version": 3, "name": name, "version": "1"}))
            archive.writestr("js/a.js", "1")
        item = extensions.add_from_file(package)
        if not key:
            manifest = extensions.root() / item["folder"] / "manifest.json"
            manifest.write_text(json.dumps({"manifest_version": 3, "name": name, "version": "1"}), encoding="utf-8")
        return item
    return tmp_path, place, add


def test_they_come_switched_off_and_know_their_former_id(computers):
    tmp_path, place, add = computers
    new, old = add("New"), add("Old", key=False)
    former = extensions.path_id((extensions.root() / old["folder"]).resolve())
    folder = tmp_path / "usb"
    folder.mkdir()
    assert extension_move.save(["B"], folder) == 0 and not (folder / extension_move.FILE).exists()
    assert extension_move.save(["A"], folder) == 2 and [path.name for path in folder.iterdir()] == [extension_move.FILE]
    key = json.loads((extensions.root() / new["folder"] / "manifest.json").read_text(encoding="utf-8"))["key"]
    place["root"] = tmp_path / "two"
    assert extension_move.restore(folder) == 2 and extension_move.restore(folder) == 0
    items = {item["id"]: item for item in extensions.items()}
    assert set(items) == {new["id"], old["id"]} and not any(item["enabled"] for item in items.values())
    assert items[old["id"]]["former"] == [former]
    assert json.loads((extensions.root() / items[new["id"]]["folder"] / "manifest.json").read_text(encoding="utf-8"))["key"] == key  # its data lies under this id
    assert extensions.enabled_paths("native", list(items)) == [] and extensions.is_wanted(items[new["id"]], list(items))
    extensions.set_enabled(new["id"], False)
    assert extensions.enabled_paths("native", list(items)) == []
    extensions.set_enabled(new["id"], True)
    assert len(extensions.enabled_paths("native", list(items))) == len(extensions.enabled_paths("native")) == 1
    for item in items.values():
        assert (extensions.root() / item["folder"] / "js/a.js").read_text() == "1"
        assert json.loads((extensions.root() / item["folder"] / "manifest.json").read_text(encoding="utf-8"))["key"]


def test_a_foreign_file_adds_nothing(computers):
    tmp_path, place, add = computers
    assert extension_move.restore(tmp_path) == 0
    (tmp_path / extension_move.FILE).write_bytes(b"x")
    with pytest.raises(ValueError):
        extension_move.restore(tmp_path)
    with zipfile.ZipFile(tmp_path / extension_move.FILE, "w") as pack:
        pack.writestr("index.json", json.dumps({"schema": 1, "items": [{"id": "chromium:" + "a" * 32}, {"id": 5}]}))
        pack.writestr("0.zip", b"not a zip")
    assert extension_move.restore(tmp_path) == 0 and extensions.items() == []
    assert not [path for path in extensions.root().iterdir() if path.name.startswith("ext-")]
