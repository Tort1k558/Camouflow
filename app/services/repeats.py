"""Tasks that start again by themselves while the program is open, and one growing table for each of them."""

from __future__ import annotations

import copy
import csv
import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import List

from app.services import run_results
from app.services.launch_results import TABLES, _rows
from app.services.steps.tables import MARK, columns_of, without_heading
from app.storage import db
from app.storage.db import _atomic_write_text

EVERY = {15: "Every 15 minutes", 30: "Every 30 minutes", 60: "Every hour", 180: "Every 3 hours", 360: "Every 6 hours", 720: "Every 12 hours", 1440: "Every day"}
LIMIT = 20
_DATE = re.compile(r"\d{4}-\d\d-\d\d")
_ID = re.compile(r"[a-f0-9]{32}")
_TABLES = threading.Lock()


NOTHING = "Nothing to write down"


def who(job: dict) -> str:
    """Whose answer it is. With a list of addresses every page has an answer of its own, or each would look like a change."""
    return " · ".join(str(part) for part in (job["profile"], job.get("launch_item")) if part)


def told(job: dict, news: str) -> str:
    """The line on the page of runs. An address can be long, so what has changed comes before it."""
    if not job.get("launch_item"):
        return f"{job['profile']}: {news}"
    return f"{news} · {str(job['launch_item']).split('://', 1)[-1]} · {job['profile']}"


def _many(inputs: dict, field: str, addresses) -> dict:
    return {"inputs": {**inputs, field: addresses[0]}, "address_field": field, "addresses": list(addresses)} if field and addresses else {"inputs": dict(inputs), "address_field": "", "addresses": []}


class Repeats:
    def __init__(self, path: Path):
        self.path = path
        self.rows: List[dict] = []
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8-sig"))
            self.rows = [row for row in saved.get("repeats", []) if isinstance(row, dict) and row.get("minutes") in EVERY and _ID.fullmatch(str(row.get("id")))]

    def _save(self, rows: List[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(self.path, json.dumps({"version": 1, "repeats": rows}, ensure_ascii=False, indent=1))
        self.rows = rows

    def add(self, workspace: str, scenario: str, profiles: List[str], inputs: dict, minutes: int, field: str = "", addresses=()) -> dict:
        if minutes not in EVERY:
            raise ValueError("Choose how often to repeat")
        if len(self.rows) >= LIMIT:
            raise ValueError(f"Up to {LIMIT} repeating tasks. Stop one first")
        row = {"id": uuid.uuid4().hex, "workspace": workspace, "scenario": scenario, "profiles": list(profiles), **_many(inputs, field, addresses),
               "minutes": minutes, "next": time.time(), "last": 0, "note": ""}
        self._save([*self.rows, row])
        return row

    def change(self, repeat_id: str, profiles: List[str], inputs: dict, minutes: int, field: str = "", addresses=()) -> None:
        """The same task goes on with its table: a shop has changed its page, and the price is shown again."""
        if minutes not in EVERY:
            raise ValueError("Choose how often to repeat")
        if not any(row["id"] == repeat_id for row in self.rows):
            raise ValueError("Unknown repeating task")
        self._save([{**row, "profiles": list(profiles), **_many(inputs, field, addresses), "minutes": minutes, "next": time.time(), "note": "", "failed_in": "", "failed_why": "", "failing": [], "checked": 0, "answer": ""}
                    if row["id"] == repeat_id else row for row in self.rows])

    def remove(self, repeat_id: str) -> None:
        self._save([row for row in self.rows if row["id"] != repeat_id])

    def due(self, workspace: str, now: float) -> List[dict]:
        return [copy.deepcopy(row) for row in self.rows if row["workspace"] == workspace and row["next"] <= now]

    def done(self, repeat_id: str, now: float, started: bool, note: str = "") -> None:
        """The next time stays on its grid. After a night with the program closed there is one run, not a queue of them."""
        rows = copy.deepcopy(self.rows)
        for row in rows:
            if row["id"] == repeat_id:
                step = row["minutes"] * 60
                row["next"] += step * (int(max(0, now - row["next"]) // step) + 1)
                row["note"] = note
                if started:
                    row["last"] = now
                    row["failed_in"] = row["failed_why"] = ""
        self._save(rows)

    def wait(self, repeat_id: str, note: str) -> None:
        """The time stays: the task runs as soon as it can."""
        if any(row["id"] == repeat_id and row["note"] != note for row in self.rows):
            self._save([{**row, "note": note} if row["id"] == repeat_id else row for row in self.rows])

    def again(self, repeat_id: str, now: float, note: str) -> None:
        self._save([{**row, "next": min(row["next"], now), "note": note} if row["id"] == repeat_id else row for row in self.rows])

    def tell(self, repeat_id: str, text: str, now: float) -> None:
        """Kept until the person opens the table: Windows drops its notification when it is set not to disturb."""
        self._save([{**row, "news": text, "news_time": now} if row["id"] == repeat_id else row for row in self.rows])

    def worked(self, repeat_id: str, profile: str, now: float = 0, answer: str = "") -> None:
        """Silence for days must not look like a task that has died: the time of the last check is shown."""
        if any(row["id"] == repeat_id for row in self.rows):
            self._save([{**row, "failing": [name for name in row.get("failing") or [] if name != profile], "checked": now or time.time(), "answer": answer[:160]}
                        if row["id"] == repeat_id else row for row in self.rows])

    def failed(self, repeat_id: str, profile: str, error: str) -> bool:
        """Shown until the next run starts: silence must not look like an answer that stays the same.

        True for the first failure in a row of this profile: a site that is down all night is told once."""
        first = any(row["id"] == repeat_id and profile not in (row.get("failing") or []) for row in self.rows)
        self._save([{**row, "failed_in": profile, "failed_why": error[:400], "failing": sorted({*(row.get("failing") or []), profile})} if row["id"] == repeat_id else row for row in self.rows])
        return first

    def seen(self, repeat_id: str) -> None:
        if any(row["id"] == repeat_id and row.get("news") for row in self.rows):
            self.tell(repeat_id, "", 0)


def folder(repeat_id: str) -> Path:
    if not _ID.fullmatch(repeat_id):
        raise ValueError("Unknown repeating task")
    return db.OUTPUTS_DIR / "repeats" / repeat_id


def keep(job: dict) -> str:
    """Add what a finished run has written. The time and the profile are added when the scenario did not write them.

    Returns the answer if it is not the one of the previous run, to tell the person; the first run is only remembered."""
    if not job.get("repeat_id") or job.get("status") != "success":
        return ""
    answers: List[str] = []
    target, root = folder(str(job["repeat_id"])), (Path(str(job.get("artifacts") or "")) / "results").resolve()
    moment = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(job.get("finished") or time.time())))
    known = columns_of(root.parent)
    with _TABLES:
        for path in run_results.files(str(job.get("artifacts") or "")):
            delimiter = TABLES.get(path.suffix.lower())
            if not delimiter:
                continue
            columns = known.get(path.relative_to(root).as_posix()) or []
            rows = without_heading(_rows(path, delimiter), columns)
            if not rows:
                continue
            dated = any(_DATE.search(cell) for row in rows for cell in row)
            named = any(job["profile"] in row for row in rows)
            page = str(job.get("launch_item") or "")
            placed = not page or all(page in row for row in rows)
            answers += [" · ".join(cell for cell in row if cell and cell not in (job["profile"], job.get("launch_item")) and not _DATE.search(cell)) for row in rows]
            rows = [([] if dated else [moment]) + ([] if named else [job["profile"]]) + ([] if placed else [page]) + row for row in rows]
            place = target / path.relative_to(root)
            place.parent.mkdir(parents=True, exist_ok=True)
            fresh = not place.exists()
            if fresh and columns:
                rows.insert(0, ([] if dated else ["Time"]) + ([] if named else ["Profile"]) + ([] if placed else ["URL"]) + columns)
            with place.open("a", encoding="utf-8", newline="") as stream:
                stream.write(MARK if fresh else "")
                csv.writer(stream, delimiter=delimiter, lineterminator="\n").writerows(rows)
        return _news(target / "last.json", who(job), answers)


def _news(place: Path, profile: str, answers: List[str]) -> str:
    """A run that writes nothing counts too: a price that is low again after a week is news."""
    try:
        known = json.loads(place.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    before = known.get(profile)
    if before != answers:
        place.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(place, json.dumps({**known, profile: answers[:200]}, ensure_ascii=False))
    if before is None or before == answers[:200]:
        return ""
    fresh = [answer for answer in answers if answer and answer not in before]
    return fresh[0][:160] if fresh else ""


def answer_of(job: dict, scenario) -> str:
    """What a good run has found, in one line. "Nothing to write down" only where a table was to be written."""
    if run_results.files(str(job.get("artifacts") or "")):
        try:
            answers = json.loads((folder(str(job["repeat_id"])) / "last.json").read_text(encoding="utf-8")).get(who(job)) or []
        except (OSError, ValueError, AttributeError):
            answers = []
        return next((str(answer) for answer in answers if answer), "")
    steps = getattr(scenario, "steps", None) or []
    writes = any(step.get("action") == "write_file" and Path(str(step.get("filename") or step.get("file") or "")).suffix.lower() in TABLES for step in steps if isinstance(step, dict))
    return NOTHING if writes else ""


def discard(job: dict) -> bool:
    """Remove the recording of an old good run. Its answers are in the table; anything else that it saved for the person stays."""
    root = Path(str(job.get("artifacts") or ""))
    try:
        if not job.get("repeat_id") or job.get("status") != "success" or not root.is_dir() or not root.resolve().is_relative_to((db.OUTPUTS_DIR / "runs").resolve()):
            return False
        if root.resolve() == (db.OUTPUTS_DIR / "runs").resolve() or any(path.suffix.lower() not in TABLES for path in run_results.files(str(root))):
            return False
        shutil.rmtree(root)
        return True
    except OSError:
        return False


def tables(repeat_id: str) -> List[Path]:
    root = folder(repeat_id)
    return sorted(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in TABLES and "shown" not in path.relative_to(root).parts) if root.is_dir() else []


def copies(repeat_id: str) -> List[Path]:
    """Excel locks the file it shows, and the next run could not add to it: a copy is opened."""
    root, made = folder(repeat_id), []
    with _TABLES:
        for path in tables(repeat_id):
            for number in range(1, 30):
                place = root / "shown" / f"{path.stem}{f' {number}' if number > 1 else ''}{path.suffix}"
                place.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.copyfile(path, place)
                except PermissionError:
                    continue
                made.append(place)
                break
    return made
