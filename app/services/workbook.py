"""A table as a file of Excel: columns as wide as their text, time as time, numbers as numbers.

From a .csv Excel makes narrow columns, and a time in them is shown as ########.
"""

from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from app.services.steps.numbers import read_number

_TIME = re.compile(r"(\d{4})-(\d\d)-(\d\d)(?:[ T](\d\d):(\d\d)(?::(\d\d))?)?")
_NUMBER = re.compile(r"-?(?:0|[1-9]\d{0,10})(?:[.,]\d{1,8})?")  # longer ones are identifiers, and 007 is not seven
# A price is a number with its currency, or one that a shop has parted with special spaces. Anything else that looks
# like a number can be a phone or an article and stays text.
_MARK = r"₽|руб\.?|р\.|€|\$|£|₴|₸|₺|zł|Br|USD|EUR|RUB"
_SPACE = r"[ \u00a0\u2000-\u200a\u202f]"
_MONEY = re.compile(rf"(?P<before>{_MARK})?{_SPACE}?(?P<number>-?\d[\d.,'\u2019 \u00a0\u2000-\u200a\u202f]*)(?P<after>{_MARK})?")
_PARTED = re.compile(r"-?\d{1,3}(?:[\u00a0\u2000-\u200a\u202f]\d{3})+(?:[.,]\d{1,2})?")
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_TYPES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
_BOOK = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="CamouFlow" sheetId="1" r:id="rId1"/></sheets></workbook>')
_BOOK_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
              '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
_STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           '<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd\\ hh:mm:ss"/></numFmts>'
           '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
           '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders>'
           '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf xfId="0"/><xf fontId="1" applyFont="1" xfId="0"/>'
           '<xf numFmtId="164" applyNumberFormat="1" xfId="0"/><xf numFmtId="49" applyNumberFormat="1" xfId="0"/></cellXfs></styleSheet>')


_OWN = 4  # styles above; the shapes of prices come after them


def _styles(shapes: Dict[str, int]) -> str:
    formats = "".join(f'<numFmt numFmtId="{200 + n}" formatCode="{escape(shape, {chr(34): "&quot;"})}"/>' for n, shape in enumerate(shapes))
    cells = "".join(f'<xf numFmtId="{200 + n}" applyNumberFormat="1" xfId="0"/>' for n in range(len(shapes)))
    return (_STYLES.replace('<numFmts count="1">', f'<numFmts count="{1 + len(shapes)}">').replace("</numFmts>", formats + "</numFmts>")
            .replace('<cellXfs count="4">', f'<cellXfs count="{_OWN + len(shapes)}">').replace("</cellXfs>", cells + "</cellXfs>"))


def _name(column: int) -> str:
    text = ""
    column += 1
    while column:
        column, rest = divmod(column - 1, 26)
        text = chr(65 + rest) + text
    return text


def _price(text: str) -> Optional[Tuple[float, str]]:
    """The number and how Excel shows it, or None for text."""
    found = _MONEY.fullmatch(text.strip())
    before, after = (found["before"] or "", found["after"] or "") if found else ("", "")
    if not found or bool(before) == bool(after) and not (not before and _PARTED.fullmatch(text.strip())):
        return None
    try:
        value = read_number(found["number"].strip())
    except ValueError:
        return None
    shape = "#,##0" if value == int(value) else "#,##0.00"
    return value, f'"{before}"{shape}' if before else f'{shape}\\ "{after}"' if after else shape


def _cell(place: str, text: str, head: bool, shapes: Dict[str, int]) -> str:
    if not head:
        time = _TIME.fullmatch(text)
        if time:
            try:
                moment = datetime(*(int(part or 0) for part in time.groups())) - datetime(1899, 12, 30)
                return f'<c r="{place}" s="2"><v>{moment.days + moment.seconds / 86400:.10f}</v></c>'
            except ValueError:
                pass
        if _NUMBER.fullmatch(text):
            return f'<c r="{place}"><v>{text.replace(",", ".")}</v></c>'
        price = _price(text)
        if price:
            return f'<c r="{place}" s="{shapes.setdefault(price[1], len(shapes) + _OWN)}"><v>{price[0]:.10g}</v></c>'
    # Inline text is never a formula, whatever a site has written there.
    return f'<c r="{place}" t="inlineStr" s="{1 if head else 3}"><is><t xml:space="preserve">{escape(_BAD.sub("", text)[:32000])}</t></is></c>' if text else ""


def write(path: Path, head: List[str], rows: List[List[str]]) -> None:
    lines = ([head] if head else []) + rows
    width = max((len(row) for row in lines), default=1)
    sizes = [max(9, min(60, max((max(map(len, row[column].splitlines() or [""])) for row in lines[:2000] if column < len(row)), default=9) + 3)) for column in range(width)]
    columns = "".join(f'<col min="{n + 1}" max="{n + 1}" width="{size}" customWidth="1"/>' for n, size in enumerate(sizes))
    view = '<sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>' if head else '<sheetView workbookViewId="0"/>'
    shapes: Dict[str, int] = {}
    body = "".join(f'<row r="{n}">' + "".join(_cell(f"{_name(c)}{n}", text, bool(head) and n == 1, shapes) for c, text in enumerate(row)) + "</row>" for n, row in enumerate(lines, 1))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f"<sheetViews>{view}</sheetViews><cols>{columns}</cols><sheetData>{body}</sheetData></worksheet>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        for name, text in (("[Content_Types].xml", _TYPES), ("_rels/.rels", _RELS), ("xl/workbook.xml", _BOOK), ("xl/_rels/workbook.xml.rels", _BOOK_RELS), ("xl/styles.xml", _styles(shapes)), ("xl/worksheets/sheet1.xml", sheet)):
            book.writestr(name, text)


def beside(table: dict, folder: Path) -> Path:
    """Excel locks the file it shows: the next one gets a number."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = Path(table["name"]).stem
    for number in range(1, 50):
        place = folder / f"{stem}{f' {number}' if number > 1 else ''}.xlsx"
        try:
            write(place, table["head"], table["rows"])
            return place
        except PermissionError:
            continue
    raise PermissionError(stem)
