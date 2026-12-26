"""A file that a person has downloaded stays after the browser is closed."""
import asyncio
import logging
from pathlib import Path

import pytest

from app.core import downloads
from app.core.downloads import DownloadKeeper, file_name, folder_for, free_path


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch):
    monkeypatch.setenv("CAMOUFLOW_DOWNLOADS_DIR", str(tmp_path / "CamouFlow"))
    return tmp_path / "CamouFlow"


@pytest.mark.parametrize("given, name", [("report.csv", "report.csv"), ("../../evil.exe", "_.._evil.exe"), ("a:b?.txt", "a_b_.txt"), ("", "download"), ("...", "download"), ("CON.txt", "_CON.txt"),
                                         ("Отчёт за май.xlsx", "Отчёт за май.xlsx"), ("x" * 300 + ".pdf", "x" * 120 + ".pdf"), ("name. ", "name")])
def test_names(given, name):
    assert file_name(given) == name


def test_nothing_is_replaced(place):
    paths = [free_path(folder_for("Shop:1"), "a.csv") for _ in range(3)]
    assert [path.name for path in paths] == ["a.csv", "a (1).csv", "a (2).csv"] and paths[0].parent.parent == place and ":" not in paths[0].parent.name


class Download:
    suggested_filename = "a.csv"

    def __init__(self, problem=None, broken=False, delay=0.0, writing=0.0):
        self.problem, self.broken, self.delay, self.writing = problem, broken, delay, writing

    async def failure(self):
        await asyncio.sleep(self.delay)
        return self.problem

    async def save_as(self, target):
        if self.broken:
            raise OSError("disk full")
        await asyncio.sleep(self.writing)
        Path(target).write_bytes(b"data")


def keep(*items, arrive=0.5):
    saved, lost = [], []

    async def run():
        keeper = DownloadKeeper("Shop", logging.getLogger("test"), saved.append, lost.append)
        for item in items:
            keeper._begin(item)
        await keeper.finish()
    downloads.ARRIVE_SECONDS, before = arrive, downloads.ARRIVE_SECONDS
    try:
        asyncio.run(run())
    finally:
        downloads.ARRIVE_SECONDS = before
    return saved, lost


def test_closing_waits_for_the_files():
    saved, lost = keep(Download(delay=0.05), Download(delay=0.1))
    # Which of two files is written first is not promised: on a slow computer the second one may be.
    assert sorted(path.name for path in saved) == ["a (1).csv", "a.csv"] and lost == [] and all(path.read_bytes() == b"data" for path in saved)


def test_a_canceled_or_broken_download_leaves_nothing(place):
    saved, lost = keep(Download(problem="canceled"), Download(broken=True))
    assert saved == [] and "a.csv was not saved" in lost[0] and not [p for p in place.rglob("*") if p.is_file()]


def test_a_file_that_has_arrived_is_written_to_the_end():
    saved, _ = keep(Download(writing=0.6), arrive=0.1)
    assert len(saved) == 1 and saved[0].read_bytes() == b"data"


def test_closing_does_not_wait_for_a_download_on_its_way(place):
    import time
    began = time.monotonic()
    saved, _ = keep(Download(delay=30), arrive=0.1)
    assert time.monotonic() - began < 5
    assert saved == [] and not [p for p in place.rglob("*") if p.is_file()]
