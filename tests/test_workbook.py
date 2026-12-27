"""The workbook that Excel gets."""
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree

import pytest

from app.services import workbook
from app.storage import db
from app.ui.bridge.operations import OperationsBridge

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def cells(path):
    with zipfile.ZipFile(path) as book:
        assert book.testzip() is None
        for name in book.namelist():
            ElementTree.fromstring(book.read(name))
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
    return {c.get("r"): (c.get("t") or "n", c.get("s"), "".join(c.itertext())) for c in sheet.iterfind(".//m:c", NS)}


@pytest.mark.parametrize("text, kind, value", [
    ("34", "n", "34"), ("-1,5", "n", "-1.5"), ("0.25", "n", "0.25"), ("007", "inlineStr", "007"), ("123456789012", "inlineStr", "123456789012"), ("+48 600", "inlineStr", "+48 600"),
    ("1 299,50 zl", "inlineStr", "1 299,50 zl"), ("=1+1", "inlineStr", "=1+1"), ("a<b>&\x01", "inlineStr", "a<b>&"), ("2026-99-99 10:00", "inlineStr", "2026-99-99 10:00")])
def test_what_a_cell_becomes(tmp_path, text, kind, value):
    workbook.write(tmp_path / "a.xlsx", [], [[text]])
    found = cells(tmp_path / "a.xlsx")["A1"]
    assert (found[0], found[2]) == (kind, value)


def test_time_is_time_and_the_heading_is_text(tmp_path):
    workbook.write(tmp_path / "a.xlsx", ["2026-12-27", "Цена"], [["2026-12-27 12:00:00", "34"], ["2026-12-27", ""]])
    found = cells(tmp_path / "a.xlsx")
    assert found["A1"][:2] == ("inlineStr", "1") and found["A2"][1] == "2" and float(found["A2"][2]) == 46383.5 and float(found["A3"][2]) == 46383 and "B3" not in found


def test_columns_after_z(tmp_path):
    workbook.write(tmp_path / "a.xlsx", [], [[str(n) for n in range(30)]])
    assert cells(tmp_path / "a.xlsx")["AD1"][2] == "29"


def test_a_file_that_excel_holds_gets_a_number(tmp_path, monkeypatch):
    real = workbook.write
    monkeypatch.setattr(workbook, "write", lambda path, *rest: (_ for _ in ()).throw(PermissionError()) if path.name == "p.xlsx" else real(path, *rest))
    assert workbook.beside({"name": "p.csv", "head": [], "rows": [["1"]]}, tmp_path).name == "p 2.xlsx"


@pytest.mark.parametrize("excel, name", [(True, "p.xlsx"), (False, "p.csv")])
def test_only_where_a_program_for_it_is(tmp_path, monkeypatch, excel, name):
    monkeypatch.setattr(db, "OUTPUTS_DIR", tmp_path)
    (tmp_path / "p.csv").write_text("Price\n34\n", encoding="utf-8")
    bridge = SimpleNamespace(opensWorkbooks=excel, _open_outside=Mock(), _notify=Mock())
    OperationsBridge.openTableFile(bridge, str(tmp_path / "p.csv"), False)
    assert bridge._open_outside.call_args.args[0][0].name == name
