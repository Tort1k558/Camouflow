"""A task waits for the files it has asked for, keeps them with its results and does not say Ready without them."""
import asyncio
import logging
import threading

import pytest

from app.core.downloads import DownloadKeeper
from app.services.steps import files
from app.services.steps.files import FileSteps


class Download:
    suggested_filename = "report.xlsx"

    def __init__(self, seconds=0.0, problem=None):
        self.seconds, self.problem = seconds, problem

    async def failure(self):
        await asyncio.sleep(self.seconds)
        return self.problem

    async def save_as(self, path):
        path.write_text("data", encoding="utf-8")


class Run(FileSteps):
    on_file_saved = None
    hold_window = False
    logger = logging.getLogger("t")

    def __init__(self, folder, downloads, ok=True, late=0.0):
        self._run_artifact_dir, self._cancel_event, self.downloads, self.ok, self.late = folder, threading.Event(), downloads, ok, late
        self._downloads = DownloadKeeper("A", self.logger, lambda path: self.on_file_saved and self.on_file_saved(path), lambda text: None)

    async def _execute_steps(self, steps, name):
        assert self.hold_window  # the step "end" must not close the browser
        for item in self.downloads:
            if self.late:
                asyncio.get_running_loop().call_later(self.late, self._downloads._begin, item)
            else:
                self._downloads._begin(item)
        return self.ok, None if self.ok else "x"


@pytest.fixture(autouse=True)
def place(monkeypatch, tmp_path):
    monkeypatch.setenv("CAMOUFLOW_DOWNLOADS_DIR", str(tmp_path / "downloads"))
    monkeypatch.setattr(files, "AFTER_CLICK", 0.6)


CLICK = [{"action": "start"}, {"action": "click"}, {"action": "end"}]


def go(run, steps=CLICK):
    return asyncio.run(run.run_to_end(steps, "S"))


def test_a_slow_file_is_waited_for_and_lies_with_the_results(tmp_path):
    run = Run(tmp_path / "run", [Download(0.7), Download()])
    assert go(run) == (True, None)
    assert sorted(path.name for path in (tmp_path / "run" / "results").iterdir()) == ["report (1).xlsx", "report.xlsx"]
    assert len(list((tmp_path / "downloads").rglob("*.xlsx"))) == 2 and run.on_file_saved is None and run.hold_window is False


def test_a_site_that_prepares_the_file_first(tmp_path):
    assert go(Run(tmp_path / "run", [Download()], late=0.3)) == (True, None) and (tmp_path / "run" / "results" / "report.xlsx").is_file()


def test_a_broken_file_is_not_ready(tmp_path):
    ok, reason = go(Run(tmp_path / "run", [Download(problem="canceled")]))
    assert not ok and reason == "The file was not downloaded: report.xlsx"


def test_a_failed_run_keeps_its_own_reason_and_a_canceled_one_does_not_wait(tmp_path):
    assert go(Run(tmp_path / "run", [Download(problem="x")], ok=False)) == (False, "x")
    run = Run(tmp_path / "b", [Download(5)])
    run._cancel_event.set()
    assert go(run) == (True, None)


def test_only_a_click_at_the_end_is_followed_by_a_wait():
    assert FileSteps._clicked_last(CLICK) and not FileSteps._clicked_last([{"action": "click"}, {"action": "extract_text"}]) and not FileSteps._clicked_last([])
