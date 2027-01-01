"""A result as a table that the program shows by itself: many computers have no Excel, and JSON is for programmers."""

from __future__ import annotations

import csv
import json
from itertools import islice
from pathlib import Path
from typing import Any, Dict, List, Optional

KINDS = {".csv", ".tsv", ".json", ".jsonl"}
ROWS, COLUMNS, CELL, SIZE = 1000, 30, 300, 20 * 1024 * 1024


def _delimiter(path: Path, line: str) -> str:
    if path.suffix.lower() == ".tsv":
        return "\t"
    return max(";,\t", key=line.count)  # the first one wins when there are none


def _records(path: Path) -> Optional[List[List[str]]]:
    text = path.read_text(encoding="utf-8-sig")
    data = json.loads(text) if path.suffix.lower() == ".json" else [json.loads(line) for line in text.splitlines() if line.strip()]
    if path.suffix.lower() == ".jsonl" and data and all(isinstance(item, list) for item in data):
        data = [row for item in data for row in item]
    if not isinstance(data, list) or not data or not all(isinstance(item, dict) for item in data):
        return None
    names = list(dict.fromkeys(str(key) for item in data for key in item))

    def cell(value: Any) -> str:
        return "" if value is None else value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return [names] + [[cell(item.get(name)) for name in names] for item in data]


def read(path: Path, limit: int = ROWS) -> Optional[Dict[str, Any]]:
    """None when this is not a table; then the file is opened as before."""
    try:
        if path.suffix.lower() not in KINDS or path.stat().st_size > SIZE:
            return None
        if path.suffix.lower() in {".json", ".jsonl"}:
            rows, named = _records(path), True
        else:
            with path.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
                delimiter = _delimiter(path, stream.readline())
                stream.seek(0)
                rows = [row for row in islice(csv.reader(stream, delimiter=delimiter), 200_000) if row]
            # Names of columns have no digits; a line of a log has at least a date.
            named = len(rows) > 1 and all(cell.strip() and not any(sign.isdigit() for sign in cell) for cell in rows[0])
    except (OSError, ValueError, csv.Error):
        return None
    if not rows:
        return None
    width = min(COLUMNS, max(len(row) for row in rows))
    even = [[cell[:CELL] for cell in row[:width]] + [""] * (width - len(row)) for row in rows]
    head, body = (even[0], even[1:]) if named else ([], even)
    return {"path": str(path), "name": path.name, "head": head, "rows": body[-limit:], "total": len(body), "columns": width}


def in_words(table: dict, language: Any) -> dict:
    """The words that the window shows, for Excel and the clipboard. The file itself stays as it is: repeats compare it."""
    if language is None:
        return table
    head = table["head"]
    return {**table, "head": [language.shown(name, "") for name in head],
            "rows": [[language.cell(head[place], cell, "") if place < len(head) else cell for place, cell in enumerate(row)] for row in table["rows"]]}


def as_text(path: Path, language: Any = None) -> str:
    """The whole table for the clipboard, as spreadsheets paste it."""
    table = read(path, limit=200_000)
    if table is None:
        return ""
    table = in_words(table, language)
    lines = ([table["head"]] if table["head"] else []) + table["rows"]
    return "\n".join("\t".join(cell.replace("\t", " ").replace("\r", "").replace("\n", " ") for cell in row) for row in lines)
