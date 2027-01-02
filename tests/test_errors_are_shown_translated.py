"""An error made in Python reaches a person through the translation, on every page."""
import io
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# What a person has written, or what the page has translated already.
PLAIN = re.compile(r"(?<![\w.])(?:\w+Bridge|model|modelData)\.\w*[eE]rror\b(?!\s*(?:===|!==))")


def test_no_page_shows_an_error_as_it_is():
    wrong = []
    for path in (ROOT / "app/qml").rglob("*.qml"):
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            for shown in re.findall(r"\btext:\s*([^;}]*)", line):
                if PLAIN.search(shown) and "language." not in shown:
                    wrong.append(f"{path.name}:{number}")
    assert not wrong


def test_an_archive_of_something_else_is_told_so(tmp_path):
    from app.core import extensions

    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("readme.txt", "x")
    extensions._unpack(data.getvalue(), tmp_path / "x")
    with pytest.raises(ValueError, match="There is no manifest.json"):
        extensions._register(tmp_path / "x", "file", "")
