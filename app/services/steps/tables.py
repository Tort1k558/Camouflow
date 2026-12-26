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
