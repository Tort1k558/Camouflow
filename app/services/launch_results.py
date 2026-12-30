"""One task started on many profiles: how it went and one table with the answers of all of them."""

from __future__ import annotations

import csv
import re
import shutil
from pathlib import Path
from typing import Dict, Iterable, List

from app.services import run_results
from app.services.steps.tables import MARK, columns_of, without_heading
from app.storage import db

DONE = {"success", "failed", "canceled", "interrupted"}
TABLES = {".csv": ";", ".tsv": "\t"}


def _by_name(job: dict) -> list:
    """Shop 2 goes before Shop 10. Every part is a pair, so that numbers and letters can be compared."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", str(job.get("profile") or "").casefold()) if part]


def newest(jobs: Iterable[dict]) -> List[dict]:
    """The runs of the last launch, one for a profile and an address: a run that was repeated counts with its last try."""
    rows = [job for job in jobs if job.get("launch_id")]
    if not rows:
        return []
    last = max(rows, key=lambda job: float(job.get("launched") or 0))["launch_id"]
    found: Dict[tuple, dict] = {}
    for job in sorted((job for job in rows if job["launch_id"] == last), key=lambda job: float(job.get("created") or 0)):
        found[job["profile"], str(job.get("launch_item") or "")] = job
    return sorted(found.values(), key=lambda job: (int(job.get("launch_place") or 0), _by_name(job)))  # pages as in the list of the person


def summary(jobs: List[dict]) -> dict:
    states = [job.get("status") for job in jobs]
    return {"id": jobs[0]["launch_id"] if jobs else "", "scenario": jobs[0].get("scenario", "") if jobs else "", "total": len(jobs), "addresses": len({job["launch_item"] for job in jobs if job.get("launch_item")}),
            "ready": states.count("success"), "failed": sum(state in DONE - {"success"} for state in states),
            "waiting": sum(state not in DONE for state in states), "files": sum(run_results.count(job) for job in jobs)}


def _rows(path: Path, delimiter: str) -> List[List[str]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
        return [row for row in csv.reader(stream, delimiter=delimiter) if row]


def _table(parts: List[tuple], target: Path) -> None:
    delimiter = TABLES[target.suffix.lower()]
    tables = [(name, _rows(path, delimiter), columns, item) for name, path, columns, item in parts]
    tables = [(name, rows, columns, item) for name, rows, columns, item in tables if rows]
    known = {tuple(columns) for _, _, columns, _ in tables}
    if len(known) == 1 and next(iter(known)):
        head = list(next(iter(known)))
        tables = [(name, without_heading(rows, head), head, item) for name, rows, _, item in tables]
    else:  # runs of older versions: every table begins with the same line
        first = {tuple(rows[0]) for _, rows, _, _ in tables}
        head = list(tables[0][1][0]) if len(tables) > 1 and len(first) == 1 and all(len(rows) > 1 for _, rows, _, _ in tables) else []
        tables = [(name, rows[1:] if head else rows, [], item) for name, rows, _, item in tables]
    named = all(name in row for name, rows, _, _ in tables for row in rows)  # the scenario writes the profile itself
    placed = all(not item or item in row for _, rows, _, item in tables for row in rows)  # and the page, when there is a list of them
    out = [[*([] if named else ["Profile"]), *([] if placed else ["URL"]), *head]] if head else []
    for name, rows, _, item in tables:
        out += [[*([] if named else [name]), *([] if placed else [item]), *row] for row in rows]
    with target.open("w", encoding="utf-8", newline="") as stream:
        stream.write(MARK)
        csv.writer(stream, delimiter=delimiter, lineterminator="\n").writerows(out)


def collect(jobs: List[dict]) -> List[Path]:
    """Made again at every opening: more profiles may have finished since then."""
    launch = str(jobs[0].get("launch_id") or "") if jobs else ""
    if not re.fullmatch(r"[a-f0-9]{32}", launch):
        return []
    folder = db.OUTPUTS_DIR / "launches" / launch
    shutil.rmtree(folder, ignore_errors=True)
    parts: Dict[str, List[tuple]] = {}
    for job in jobs:
        root = Path(str(job.get("artifacts") or "")) / "results"
        columns = columns_of(root.parent)
        for path in run_results.files(str(job.get("artifacts") or "")):
            name = path.relative_to(root.resolve()).as_posix()
            parts.setdefault(name, []).append((job["profile"], path, columns.get(name) or [], str(job.get("launch_item") or "")))
    made = []
    for name, found in sorted(parts.items()):
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() in TABLES:
            _table(found, target)
            made.append(target)
            continue
        for profile, path, _, item in found:
            whose = " - ".join(re.sub(r"[^0-9A-Za-zА-Яа-яЁё _.-]", "_", part)[:60].rstrip(" .") for part in (profile, item.split("://", 1)[-1]) if part)
            own, number = target.with_name(f"{target.stem} - {whose}{target.suffix}"), 2
            while own.exists():  # long addresses may begin alike; no page may take the place of another
                own, number = target.with_name(f"{target.stem} - {whose} ({number}){target.suffix}"), number + 1
            shutil.copy2(path, own)
            made.append(own)
    return made
