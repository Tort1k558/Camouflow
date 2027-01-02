"""A second copy into the same folder never spoils the first: a stick may be full, and only some profiles may be chosen."""
import json
import zipfile
from pathlib import Path

import pytest

from app.services import extension_move, workspace_move


def full(*_, **__):
    raise OSError(28, "No space left on device")


@pytest.fixture
def shelf(monkeypatch, tmp_path):
    """Extensions that are used by the profiles of the same name."""
    for name in ("one", "two"):
        (tmp_path / "ext" / name).mkdir(parents=True)
        (tmp_path / "ext" / name / "manifest.json").write_text(json.dumps({"key": "k", "name": name}), encoding="utf-8")
    monkeypatch.setattr(extension_move, "_used", lambda names: [{"id": name} for name in names])
    monkeypatch.setattr(extension_move.extensions, "_folder", lambda item: tmp_path / "ext" / item["id"])
    folder = tmp_path / "stick"
    folder.mkdir()
    return folder


def inside(folder):
    with zipfile.ZipFile(folder / extension_move.FILE) as pack:
        items = json.loads(pack.read("index.json"))["items"]
        found = {}
        for number, item in enumerate(items):
            with pack.open(f"{number}.zip") as data, zipfile.ZipFile(data) as one:
                found[item["id"]] = json.loads(one.read("manifest.json"))["name"]
    return found


def test_extensions_of_profiles_that_were_copied_before_stay(shelf):
    assert extension_move.save(["one", "two"], shelf) == 2
    extension_move.save(["two"], shelf)
    assert inside(shelf) == {"two": "two", "one": "one"}
    extension_move.save([], shelf)
    assert set(inside(shelf)) == {"one", "two"}


def test_a_full_stick_leaves_the_old_extensions(shelf, monkeypatch):
    extension_move.save(["one"], shelf)
    monkeypatch.setattr(extension_move.zipfile.ZipFile, "writestr", full)
    with pytest.raises(OSError):
        extension_move.save(["one", "two"], shelf)
    monkeypatch.undo()
    assert inside(shelf) == {"one": "one"} and [item.name for item in shelf.iterdir()] == [extension_move.FILE]


def test_an_old_pack_that_cannot_be_read_does_not_stop_the_new_one(shelf):
    (shelf / extension_move.FILE).write_bytes(b"cut")
    assert extension_move.save(["one"], shelf) == 1 and inside(shelf) == {"one": "one"}


def test_a_full_stick_leaves_the_old_scenarios_and_proxies(monkeypatch, tmp_path):
    monkeypatch.setattr(workspace_move.db, "db_get_scenarios", lambda: [])
    monkeypatch.setattr(workspace_move.db, "db_get_setting", lambda key: None)
    workspace_move.save(tmp_path)
    good = (tmp_path / workspace_move.FILE).read_bytes()
    real = Path.write_text

    def cut(self, text, *args, **kwargs):
        real(self, text[:20], *args, **kwargs)
        full()
    monkeypatch.setattr(Path, "write_text", cut)
    with pytest.raises(OSError):
        workspace_move.save(tmp_path)
    assert (tmp_path / workspace_move.FILE).read_bytes() == good and len(list(tmp_path.iterdir())) == 1
