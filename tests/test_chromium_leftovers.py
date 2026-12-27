"""Only old statistics files are removed, and nothing outside their folder."""
from pathlib import Path

from app.core import chromium_leftovers


def test_only_statistics_go(tmp_path):
    folder = tmp_path / "BrowserMetrics"
    (folder / "deep").mkdir(parents=True)
    keep = [tmp_path / "BrowserMetrics-spare.pma", tmp_path / "Local State", folder / "note.txt", folder / "deep/a.pma"]
    for path in keep:
        path.write_bytes(b"x")
    for number in range(3):
        (folder / f"BrowserMetrics-{number}.pma").write_bytes(b"x" * 100)
    assert chromium_leftovers.sweep(tmp_path) == 300
    assert all(path.exists() for path in keep) and not list(folder.glob("*.pma"))
    assert chromium_leftovers.sweep(tmp_path) == 0 and chromium_leftovers.sweep(tmp_path / "none") == 0


def test_a_file_in_use_stays_and_the_rest_goes(tmp_path, monkeypatch):
    folder = tmp_path / "BrowserMetrics"
    folder.mkdir()
    for name in ("a.pma", "b.pma"):
        (folder / name).write_bytes(b"x" * 10)
    real = Path.unlink
    monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: (_ for _ in ()).throw(PermissionError()) if self.name == "a.pma" else real(self, *a, **k))
    assert chromium_leftovers.sweep(tmp_path) == 10 and (folder / "a.pma").exists()
