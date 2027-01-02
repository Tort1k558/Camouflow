"""Persistent, bounded desktop job queue. Execution is supplied by the UI bridge."""

from __future__ import annotations

import copy
import json
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from app.storage.db import _atomic_write_text

TERMINAL = {"success", "failed", "canceled", "interrupted"}
LOGGER = logging.getLogger(__name__)
_JOB_LINE = json.JSONEncoder(ensure_ascii=False)


class RunQueue:
    def __init__(self, path: Path, runner: Callable, changed: Callable = lambda: None, finished: Callable = lambda job: None,
                 finished_many: Callable | None = None):
        self.path = path
        self.runner = runner
        self.changed = changed
        self.finished = finished
        self.finished_many = finished_many or (lambda jobs: [finished(job) for job in jobs])
        self._lock = threading.RLock()
        self._active: dict[str, threading.Event] = {}
        self._workers: dict[str, threading.Thread] = {}
        self._handed: dict[str, dict] = {}  # a worker began with this run and goes on with that one
        self.paused = True
        self.parallelism = 1
        self.jobs: list[dict] = []
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8-sig"))
            if saved.get("version") != 1 or not isinstance(saved.get("jobs"), list):
                raise ValueError("Unsupported or invalid queue file")
            self.jobs = saved["jobs"]
            self.parallelism = max(1, min(8, int(saved.get("parallelism", 1))))
            for job in self.jobs:
                if job["status"] == "running":
                    job.update(status="interrupted", error="Application stopped during execution; review results before retrying.", finished=time.time())
                    self._record_finished(job)
            self._save()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # One run per line: indentation would switch Python to its slow encoder, and this file is written at every event.
        jobs = ",\n".join(map(_JOB_LINE.encode, self.jobs))
        _atomic_write_text(self.path, f'{{"version": 1, "parallelism": {json.dumps(self.parallelism)}, "jobs": [\n{jobs}\n]}}')

    def snapshot(self):
        """The runs as they are now. Steps and inputs are shared, not copied: nobody may change them in place."""
        with self._lock:
            return [dict(job) for job in self.jobs]

    def enqueue(self, specs: list[dict], due: float):
        if not specs or not isinstance(due, (int, float)) or not 0 <= due < 32503680000:
            raise ValueError("Select profiles and a valid execution time")
        with self._lock:
            pending = sum(j["status"] not in TERMINAL for j in self.jobs)
            if pending + len(specs) > 500:
                raise ValueError("Queue safety limit: 500 unfinished jobs")
            if len(json.dumps([*self.jobs, *specs]).encode("utf-8")) > 32 * 1024 * 1024:
                raise ValueError("Queue storage exceeds 32 MiB. Remove finished jobs before adding more.")
            original_jobs = list(self.jobs)
            try:
                for spec in specs:
                    self.jobs.append({**copy.deepcopy(spec), "id": uuid.uuid4().hex, "status": "queued", "due": due,
                                      "created": time.time(), "started": 0, "finished": 0, "error": "", "artifacts": ""})
                self._save()
            except Exception:
                self.jobs = original_jobs
                raise
        self.changed()

    def forget_repeat(self, repeat_id: str) -> None:
        """Finished runs of a repeating task stay in the history; here they would fill the queue."""
        with self._lock:
            original_jobs = self.jobs
            self.jobs = [job for job in self.jobs if job.get("repeat_id") != repeat_id or job["status"] not in TERMINAL]
            if len(self.jobs) == len(original_jobs):
                return
            try:
                self._save()
            except Exception:
                self.jobs = original_jobs
                raise

    def clear_finished(self, workspace=None):
        with self._lock:
            original_jobs = self.jobs
            self.jobs = [j for j in self.jobs if j["status"] not in TERMINAL or (workspace is not None and j.get("workspace") != workspace)]
            try:
                self._save()
            except Exception:
                self.jobs = original_jobs
                raise
        self.changed()

    def configure(self, parallelism: int, paused: bool):
        if not 1 <= parallelism <= 8:
            raise ValueError("Parallelism must be between 1 and 8")
        with self._lock:
            original_configuration = self.parallelism, self.paused
            self.parallelism, self.paused = parallelism, paused
            try:
                self._save()
            except Exception:
                self.parallelism, self.paused = original_configuration
                raise
        self.changed()

    def cancel(self, job_id: str = "", workspace=None):
        canceled = []
        original_finished = []
        with self._lock:
            for job in self.jobs:
                if workspace is not None and job.get("workspace") != workspace:
                    continue
                if job_id and job["id"] != job_id:
                    continue
                if job["id"] in self._active:
                    self._active[job["id"]].set()
                elif job["status"] == "queued":
                    original_finished.append((job, job["finished"]))
                    job.update(status="canceled", finished=time.time())
                    canceled.append(copy.deepcopy(job))
            try:
                self._save()
            except Exception:
                for job, finished in original_finished:
                    job.update(status="queued", finished=finished)
                raise
        if canceled:
            try:
                self.finished_many(canceled)
            except Exception as exc:
                LOGGER.error("Run history could not be saved (%s). Preserve the queue until storage is repaired.", type(exc).__name__)
        self.changed()

    def tick(self, workspace=None):
        launched = False
        with self._lock:
            if self.paused:
                return
            busy_profiles = {j["profile"] for j in self.jobs if j["id"] in self._active}
            for job in self.jobs:
                if workspace is not None and job.get("workspace") != workspace:
                    continue
                if len(self._active) >= self.parallelism:
                    break
                if job["status"] != "queued" or job["due"] > time.time() or job["profile"] in busy_profiles:
                    continue
                event = threading.Event()
                original_started = job["started"]
                job.update(status="running", started=time.time())
                try:
                    self._save()
                except Exception:
                    job.update(status="queued", started=original_started)
                    self.paused = True
                    raise
                self._active[job["id"]] = event
                busy_profiles.add(job["profile"])
                worker = threading.Thread(target=self._execute, args=(job, event), daemon=True, name="camouflow-queue")
                self._workers[job["id"]] = worker
                worker.start()
                launched = True
        if launched:
            self.changed()

    def _follower(self, job):
        """The next page of the same list for the same profile."""
        if self.paused or not job.get("launch_item") or not job.get("launch_id"):
            return None
        same = ("launch_id", "profile", "workspace", "scenario")
        return next((other for other in self.jobs if other is not job and other["status"] == "queued" and other["due"] <= time.time() and all(other.get(key) == job.get(key) for key in same)), None)

    def has_follower(self, job_id: str) -> bool:
        with self._lock:
            return any(job["id"] == job_id and self._follower(job) is not None for job in self.jobs)

    def hand_over(self, job_id: str, result: dict):
        """End a successful run and begin the next page of its list in the same worker; None when there is nothing to go on with."""
        with self._lock:
            job = next((item for item in self.jobs if item["id"] == job_id), None)
            event = self._active.get(job_id)
            if job is None or event is None or event.is_set() or result.get("status") != "success":
                return None
            following = self._follower(job)
            if following is None:
                return None
            before = dict(job), dict(following)
            job.update({key: result[key] for key in ("status", "error", "artifacts", "step") if key in result}, finished=time.time())
            following.update(status="running", started=time.time())
            try:
                self._save()
            except Exception:
                job.update(before[0])
                following.update(before[1])
                return None
            self._active[following["id"]] = self._active.pop(job_id)
            if job_id in self._workers:
                self._workers[following["id"]] = self._workers.pop(job_id)
            self._handed[next((first for first, now in self._handed.items() if now is job), job_id)] = following
            finished_job, next_job = copy.deepcopy(job), copy.deepcopy(following)
        self._record_finished(finished_job)
        self.changed()
        return next_job

    def _execute(self, job, event):
        try:
            result = self.runner(copy.deepcopy(job), event)
            result = dict(result or {})
            result["status"] = "canceled" if event.is_set() else result.get("status", "failed")
            if result["status"] not in TERMINAL:
                raise ValueError("Invalid job result")
        except Exception as exc:
            result = {"status": "canceled" if event.is_set() else "failed", "error": str(exc)}
        with self._lock:
            job = self._handed.pop(job["id"], job)
            job.update({key: result[key] for key in ("status", "error", "artifacts", "step") if key in result}, finished=time.time())
            finished_job = copy.deepcopy(job)
            self._active.pop(job["id"], None)
            self._workers.pop(job["id"], None)
            try:
                self._save()
            except Exception as exc:
                self.paused = True
                LOGGER.error("Queue paused: completed run state could not be saved (%s). Check storage before resuming.", type(exc).__name__)
        self._record_finished(finished_job)
        self.changed()

    def _record_finished(self, job):
        if job.get("status") == "failed":  # the reason is in the log already, but not whose it was
            LOGGER.info("Task %s failed in profile %s", job.get("scenario"), job.get("profile"))
        try:
            self.finished(copy.deepcopy(job))
        except Exception as exc:
            LOGGER.error("Run history could not be saved (%s). Preserve the queue until storage is repaired.", type(exc).__name__)

    def shutdown(self):
        with self._lock:
            self.paused = True
            for event in self._active.values():
                event.set()
            workers = list(self._workers.values())
        deadline = time.monotonic() + 8
        for worker in workers:
            if worker is not threading.current_thread():
                worker.join(max(0, deadline - time.monotonic()))
