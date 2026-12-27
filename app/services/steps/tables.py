"""Tables from pages as files that Excel shows as tables.

A table is taken from a page as JSON. Written into a file .csv it becomes rows and columns; in any other file it stays JSON.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any, List, Optional

SPREADSHEETS = {".csv", ".tsv"}
MARK = "\ufeff"  # without it Excel reads UTF-8 as the old encoding of Windows, and Cyrillic turns into signs


def rows_of(name: str, payload: str) -> Optional[List[dict]]:
    if Path(name).suffix.lower() not in SPREADSHEETS or not payload.lstrip().startswith("[{"):
        return None
    try:
        rows = json.loads(payload)
    except ValueError:
        return None
    return rows if isinstance(rows, list) and all(isinstance(row, dict) for row in rows) else None


def _cell(value: Any) -> str:
    text = "" if value is None else value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    # The text comes from a site: Excel would run =HYPERLINK(...) as a formula. Numbers and phones stay as they are.
    if text[:1] in ("=", "@", "\t", "\r") or text[:1] in ("+", "-") and not re.fullmatch(r"[+-][\d\s().,:%-]*", text):
        return "'" + text
    return text


def _line(cells: List[str], name: str) -> str:
    made = io.StringIO()
    csv.writer(made, delimiter="\t" if Path(name).suffix.lower() == ".tsv" else ";", lineterminator="").writerow(cells)
    return made.getvalue()


COLUMNS = "columns.json"  # beside the results of a run: later nobody has to guess whether the first line is a heading


def names_of(name: str, text: str, rows: Optional[List[dict]]) -> List[str]:
    """Columns of a table from a page, or those that the step names itself. Other files have none."""
    if rows is not None:
        return [_cell(column) for column in dict.fromkeys(str(key) for row in rows for key in row)]
    if Path(name).suffix.lower() not in SPREADSHEETS:
        return []
    return [part.strip() for part in text.split(";")] if text.strip() else []


def heading(name: str, columns: List[str]) -> str:
    return _line(columns, name)


def columns_of(artifacts: Path) -> dict:
    try:
        found = json.loads((artifacts / COLUMNS).read_text(encoding="utf-8"))
        return {str(name): [str(cell) for cell in cells] for name, cells in found.items() if isinstance(cells, list)} if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


_STAMP = re.compile(r"(^|[;\t\"])(\d{4}-\d\d-\d\d)-(\d\d)-(\d\d)-(\d\d)(?=[;\t\"\r\n]|$)", re.MULTILINE)


def readable(text: str) -> str:
    """{{timestamp}} is made for names of files. In a cell of its own it becomes a time that Excel sorts and draws."""
    return _STAMP.sub(r"\1\2 \3:\4:\5", text)


def without_heading(rows: List[List[str]], columns: Optional[List[str]]) -> List[List[str]]:
    return [row for row in rows if row != columns] if columns else rows


def as_lines(name: str, rows: List[dict], existing: Optional[Path]) -> str:
    """The names of the columns come first, but not again when the file has the same ones."""
    columns = list(dict.fromkeys(str(key) for row in rows for key in row))
    head, start = _line([_cell(column) for column in columns], name), ""
    if existing is not None:
        try:
            with existing.open(encoding="utf-8-sig", errors="replace") as stream:
                start = stream.readline().rstrip("\r\n")
        except OSError:
            pass
    body = [_line([_cell(row.get(column)) for column in columns], name) for row in rows]
    return "\n".join(([] if start == head else [head]) + body)
