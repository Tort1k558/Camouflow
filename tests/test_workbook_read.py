"""An Excel file as Excel writes it: shared strings, dates as numbers, gaps between cells."""
import zipfile

import pytest

from app.services.task_inputs import csv_rows, csv_template, prepare_recording
from app.services.workbook_read import NotATable, rows

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def book(path, sheet, strings=(), extra=None):
    parts = {
        "xl/workbook.xml": f'<workbook {NS}><sheets><sheet name="Hidden" sheetId="1" state="hidden" r:id="rId9"/><sheet name="List" sheetId="2" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId9" Target="worksheets/none.xml"/></Relationships>',
        "xl/styles.xml": f'<styleSheet {NS}><numFmts count="2"><numFmt numFmtId="164" formatCode="dd\\.mm\\.yyyy"/><numFmt numFmtId="165" formatCode="#,##0.00 &quot;days&quot;"/></numFmts><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="22"/><xf numFmtId="165"/></cellXfs></styleSheet>',
        "xl/sharedStrings.xml": f"<sst {NS}>" + "".join(f"<si><t>{text}</t></si>" if not text.startswith("<") else f"<si>{text}</si>" for text in strings) + "</sst>",
        "xl/worksheets/sheet1.xml": f"<worksheet {NS}><sheetData>{sheet}</sheetData></worksheet>", **(extra or {})}
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return path


def test_cells_are_read_as_a_person_sees_them(tmp_path):
    sheet = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2"><v>79161234567</v></c><c r="B2" s="1"><v>46023</v></c><c r="C2" s="2"><v>46023.5</v></c><c r="D2" s="3"><v>1.5</v></c><c r="E2" t="b"><v>1</v></c><c r="F2" t="inlineStr"><is><t>in</t></is></c></row><row r="3"><c r="A3"/></row>')
    assert rows(book(tmp_path / "a.xlsx", sheet, ["Имя", "<r><t>Го</t></r><r><t>род</t></r>"])) == [["Имя", "", "Город", "", "", ""], ["79161234567", "01.01.2026", "01.01.2026 12:00", "1.5", "TRUE", "in"]]


def test_our_own_table_comes_back(tmp_path):
    from app.services import workbook

    workbook.write(tmp_path / "b.xlsx", ["Name", "Phone"], [["Анна", "+7 916"], ["Борис", ""]])
    assert rows(tmp_path / "b.xlsx") == [["Name", "Phone"], ["Анна", "+7 916"], ["Борис", ""]]


@pytest.mark.parametrize("make", [lambda p: p.write_bytes(b"not a file of Excel"), lambda p: book(p, "", extra={"xl/workbook.xml": "<broken"}), lambda p: book(p, "", extra={"xl/sharedStrings.xml": '<!DOCTYPE x [<!ENTITY a "b">]><sst/>'})])
def test_other_files_are_refused(tmp_path, make):
    make(tmp_path / "c.xlsx")
    with pytest.raises(NotATable):
        rows(tmp_path / "c.xlsx")


STEPS = prepare_recording([{"action": "start", "tag": "Start"}, {"action": "type", "tag": "a", "selector": "#a", "selector_type": "css", "value": "x"}, {"action": "type", "tag": "b", "selector": "#b", "selector_type": "css", "value": "y"}],
                          [{"name": "input_1", "label": "Имя", "value": "x"}, {"name": "input_2", "label": "Город", "value": "y"}])


def test_extra_columns_do_not_matter_and_are_named():
    unused = []
    found = csv_rows(STEPS, "Телефон;Город;Имя;\r\n1;Омск;Анна;\r\n".encode("cp1251"), ",", unused)
    assert found[0]["inputs"] == {"input_1": "Анна", "input_2": "Омск"} and unused == ["Телефон"]


def test_the_template_and_the_refusal_speak_as_the_page_does():
    assert csv_template(STEPS, ";") == "Имя;Город\r\n"
    with pytest.raises(ValueError, match="these columns: Имя, Город"):
        csv_rows(STEPS, "Имя;Телефон\r\nАнна;1\r\n".encode(), ";")
    with pytest.raises(ValueError, match="these columns"):
        csv_rows(STEPS, "Имя;Имя;Город\r\nА;Б;В\r\n".encode(), ";")
