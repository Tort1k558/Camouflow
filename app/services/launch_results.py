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


def newest(jobs: Iterable[dict]) -> List[dict]:
    """The runs of the last launch, one for a profile: a run that was repeated counts with its last try."""
    rows = [job for job in jobs if job.get("launch_id")]
    if not rows:
        return []
    last = max(rows, key=lambda job: float(job.get("launched") or 0))["launch_id"]
    found: Dict[str, dict] = {}
    for job in sorted((job for job in rows if job["launch_id"] == last), key=lambda job: float(job.get("created") or 0)):
        found[job["profile"]] = job
    return list(found.values())


def summary(jobs: List[dict]) -> dict:
    states = [job.get("status") for job in jobs]
    return {"id": jobs[0]["launch_id"] if jobs else "", "scenario": jobs[0].get("scenario", "") if jobs else "", "total": len(jobs),
            "ready": states.count("success"), "failed": sum(state in DONE - {"success"} for state in states),
            "waiting": sum(state not in DONE for state in states), "files": sum(run_results.count(job) for job in jobs)}


def _rows(path: Path, delimiter: str) -> List[List[str]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
        return [row for row in csv.reader(stream, delimiter=delimiter) if row]


def _table(parts: List[tuple], target: Path) -> None:
    delimiter = TABLES[target.suffix.lower()]
    tables = [(name, _rows(path, delimiter), columns) for name, path, columns in parts]
    tables = [(name, rows, columns) for name, rows, columns in tables if rows]
    known = {tuple(columns) for _, _, columns in tables}
    if len(known) == 1 and next(iter(known)):
        head = list(next(iter(known)))
        tables = [(name, without_heading(rows, head), head) for name, rows, _ in tables]
    else:  # runs of older versions: every table begins with the same line
        first = {tuple(rows[0]) for _, rows, _ in tables}
        head = list(tables[0][1][0]) if len(tables) > 1 and len(first) == 1 and all(len(rows) > 1 for _, rows, _ in tables) else []
        tables = [(name, rows[1:] if head else rows, []) for name, rows, _ in tables]
    named = all(name in row for name, rows, _ in tables for row in rows)  # the scenario writes the profile itself
    out = [head if named else ["Profile", *head]] if head else []
    for name, rows, _ in tables:
        out += [row if named else [name, *row] for row in rows]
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
            parts.setdefault(name, []).append((job["profile"], path, columns.get(name) or []))
    made = []
    for name, found in sorted(parts.items()):
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() in TABLES:
            _table(found, target)
            made.append(target)
            continue
        for profile, path, _ in found:
            own = target.with_name(f"{target.stem} - {re.sub(r'[^0-9A-Za-zА-Яа-яЁё _.-]', '_', profile)[:60]}{target.suffix}")
            shutil.copy2(path, own)
            made.append(own)
    return made
