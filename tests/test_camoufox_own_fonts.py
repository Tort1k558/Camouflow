"""The copy of Camoufox without foreign fonts is complete, made once and follows the browser."""
import os
import subprocess
import sys
import threading
from pathlib import Path

from app.core import camoufox_own_fonts as subject


def browser(tmp_path, text="1"):
    root = tmp_path / "Cache/browsers/official/152"
    for name in ("camoufox.exe", "xul.dll", "defaults/pref/a.js", "browser/omni.ja", "fonts/Menlo.ttc", "fonts/TwemojiMozilla.ttf"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).unlink(missing_ok=True)
        (root / name).write_text(text + name, encoding="utf-8")
    return root / "camoufox.exe"


def names(executable):
    root = os.path.dirname(executable)
    return sorted(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/") for folder, _, files in os.walk(root) for name in files)


def test_everything_but_the_foreign_fonts(tmp_path):
    source = browser(tmp_path)
    clean = subject.without_foreign_fonts(str(source))
    assert names(clean) == ["browser/omni.ja", "camoufox.exe", "defaults/pref/a.js", "fonts/TwemojiMozilla.ttf", "xul.dll"]
    assert os.path.samefile(clean, source) and (source.parent / "fonts/Menlo.ttc").exists() and "browsers" not in clean.replace(os.sep, "/").split("/")
    before = os.stat(os.path.dirname(clean)).st_ino
    assert subject.without_foreign_fonts(str(source)) == clean and os.stat(os.path.dirname(clean)).st_ino == before
    assert subject.without_foreign_fonts(clean) is None


def test_a_browser_downloaded_again_is_copied_again(tmp_path):
    first = subject.without_foreign_fonts(str(browser(tmp_path)))
    second = subject.without_foreign_fonts(str(browser(tmp_path, "2")))
    assert first == second and open(second, encoding="utf-8").read() == "2camoufox.exe" and len(os.listdir(os.path.dirname(os.path.dirname(second)))) == 1


def test_several_profiles_at_once(tmp_path):
    source, found = str(browser(tmp_path)), []
    threads = [threading.Thread(target=lambda: found.append(subject.without_foreign_fonts(source))) for _ in range(6)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert len(set(found)) == 1 and found[0] and len(names(found[0])) == 5


def test_without_a_font_folder_the_original_is_used(tmp_path):
    (tmp_path / "firefox.exe").write_text("x", encoding="utf-8")
    assert subject.without_foreign_fonts(str(tmp_path / "firefox.exe")) is None


def test_several_processes_at_once(tmp_path):
    source = str(browser(tmp_path))
    code = f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r}); from app.core.camoufox_own_fonts import without_foreign_fonts as f; print(f({source!r}))"
    running = [subprocess.Popen([sys.executable, "-X", "utf8", "-c", code], stdout=subprocess.PIPE, text=True, encoding="utf-8") for _ in range(5)]
    found = {process.communicate(timeout=60)[0].strip() for process in running}
    assert len(found) == 1 and len(names(found.pop())) == 5
