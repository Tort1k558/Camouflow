"""The first sheet of an .xlsx file as rows of text. Only what an exported list needs: no formulas, no styles."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import List
from xml.etree import ElementTree

MAX_UNPACKED = 512 * 1024 * 1024
_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _text(node) -> str:
    """Text can be cut into pieces with their own styles; notes about pronunciation are not a part of it."""
    return "".join(piece.text or "" for part in ([node] if node.find(f"{_MAIN}r") is None else node.findall(f"{_MAIN}r")) for piece in part.findall(f"{_MAIN}t"))


def _column(place: str) -> int:
    number = 0
    for letter in re.match(r"[A-Z]*", place.upper())[0]:
        number = number * 26 + ord(letter) - 64
    return number - 1


def _first_sheet(book: zipfile.ZipFile) -> str:
    try:
        sheet = ElementTree.fromstring(book.read("xl/workbook.xml")).find(f"{_MAIN}sheets/{_MAIN}sheet")
        links = {link.get("Id"): link.get("Target") or "" for link in ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        target = links[sheet.get(_LINK)]
        return target.lstrip("/") if target.startswith("/") else "xl/" + target
    except (KeyError, AttributeError):
        return "xl/worksheets/sheet1.xml"


def rows(path: Path) -> List[List[str]]:
    try:
        with zipfile.ZipFile(path) as book:
            if sum(entry.file_size for entry in book.infolist()) > MAX_UNPACKED:
                raise ValueError("The file is too large")
            shared = [_text(node) for node in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in book.namelist() else []
            found = []
            with book.open(_first_sheet(book)) as stream:
                for _, row in ElementTree.iterparse(stream):
                    if row.tag != f"{_MAIN}row":
                        continue
                    cells: List[str] = []
                    for cell in row.findall(f"{_MAIN}c"):
                        at, kind = _column(cell.get("r") or ""), cell.get("t")
                        value = cell.findtext(f"{_MAIN}v") or ""
                        if kind == "s":
                            value = shared[int(value)] if value else ""
                        elif kind == "inlineStr":
                            inline = cell.find(f"{_MAIN}is")
                            value = _text(inline) if inline is not None else ""
                        elif re.fullmatch(r"-?\d+\.0", value):
                            value = value[:-2]
                        cells += [""] * ((at if at >= 0 else len(cells)) - len(cells)) + [value]
                    found.append(cells)
                    row.clear()
            return found
    except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError):
        raise ValueError("The Excel file cannot be read") from None
