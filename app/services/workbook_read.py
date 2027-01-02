"""The first sheet of an Excel file as rows of text, so that nobody has to save it as CSV first."""

from __future__ import annotations

import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List
from xml.etree import ElementTree

LIMIT = 32 * 1024 * 1024  # unpacked, for each part
_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_DATES = {*range(14, 23), *range(45, 48)}  # formats of Excel itself


class NotATable(ValueError):
    pass


def _part(book: zipfile.ZipFile, name: str):
    if book.getinfo(name).file_size > LIMIT:
        raise NotATable("The Excel file is too large")
    text = book.read(name)
    if b"<!DOCTYPE" in text[:2000] or b"<!ENTITY" in text:
        raise NotATable("The table cannot be read. Save it in Excel as CSV")
    return ElementTree.fromstring(text)


def _words(node) -> str:
    """Text of a cell; the hints for reading hieroglyphs are not a part of it."""
    return "".join(piece.text or "" for piece in node.iter(_MAIN + "t") if piece not in {t for hint in node.iter(_MAIN + "rPh") for t in hint.iter(_MAIN + "t")})


def _date_styles(book: zipfile.ZipFile) -> List[bool]:
    if "xl/styles.xml" not in book.namelist():
        return []
    root = _part(book, "xl/styles.xml")
    own = {int(row.get("numFmtId") or 0): row.get("formatCode") or "" for row in root.iter(_MAIN + "numFmt")}
    plain = lambda code: re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code)  # noqa: E731
    styles = root.find(_MAIN + "cellXfs")
    return [number in _DATES or bool(re.search(r"[dyhs]", plain(own.get(number, "")), re.I)) for number in (int(row.get("numFmtId") or 0) for row in (styles if styles is not None else []))]


def _number(text: str, date: bool) -> str:
    try:
        value = float(text)
    except ValueError:
        return text
    if date and 0 < value < 2958466:
        moment = datetime(1899, 12, 30) + timedelta(seconds=round(value * 86400))
        if value < 1:
            return moment.strftime("%H:%M")
        return moment.strftime("%d.%m.%Y" if moment.hour == moment.minute == moment.second == 0 else "%d.%m.%Y %H:%M")
    return str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)


def _column(place: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]*", place)[0]:
        number = number * 26 + ord(letter) - 64
    return number - 1


def rows(path: Path, limit: int = 2000) -> List[List[str]]:
    """As a person sees them: 79161234567 and not 7.9E+10, a date as a date."""
    try:
        with zipfile.ZipFile(path) as book:
            links = {row.get("Id"): row.get("Target") or "" for row in _part(book, "xl/_rels/workbook.xml.rels")}
            first = next(sheet for sheet in _part(book, "xl/workbook.xml").iter(_MAIN + "sheet") if sheet.get("state") in (None, "visible"))
            target = links[first.get(_LINK)]
            name = target.lstrip("/") if target.startswith("/") else "xl/" + target
            shared = [_words(row) for row in _part(book, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in book.namelist() else []
            dates = _date_styles(book)
            found: List[List[str]] = []
            for row in _part(book, name).iter(_MAIN + "row"):
                cells: Dict[int, str] = {}
                for cell in row.iter(_MAIN + "c"):
                    kind, value = cell.get("t") or "n", cell.find(_MAIN + "v")
                    text = value.text or "" if value is not None else ""
                    if kind == "s":
                        text = shared[int(text)] if text else ""
                    elif kind == "inlineStr":
                        text = _words(cell)
                    elif kind == "b":
                        text = {"1": "TRUE", "0": "FALSE"}.get(text, text)
                    elif kind == "n" and text:
                        style = int(cell.get("s") or 0)
                        text = _number(text, style < len(dates) and dates[style])
                    place = _column(cell.get("r") or "") if cell.get("r") else len(cells)
                    if 0 <= place < 1000:
                        cells[place] = text
                found.append([cells.get(place, "") for place in range(max(cells, default=-1) + 1)])
                if len(found) > limit:
                    raise NotATable("The Excel file is too large")
    except NotATable:
        raise
    except (zipfile.BadZipFile, KeyError, IndexError, StopIteration, ValueError, ElementTree.ParseError) as error:
        raise NotATable("The table cannot be read. Save it in Excel as CSV") from error
    while found and not any(cell.strip() for cell in found[-1]):
        found.pop()
    width = max(map(len, found), default=0)
    return [row + [""] * (width - len(row)) for row in found]
