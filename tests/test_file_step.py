"""A step that opens a file waits for the download and does not ask for the file twice."""
import asyncio
from types import SimpleNamespace

import pytest

from app.services.steps import files
from app.services.steps.base import StepResult


class Page:
    def __init__(self):
        self.listeners = []

    def on(self, _, listener):
        assert hasattr(listener, "__dict__")  # the driver writes a mark into it
        self.listeners.append(listener)

    def remove_listener(self, _, listener):
        self.listeners.remove(listener)


def run(error, problem=None, slow=0, file=True):
    page, asked = Page(), []

    async def failure():
        await asyncio.sleep(slow)
        return problem

    class Base:
        async def _action_goto(self, step):
            asked.append(step)
            if error:
                if file:
                    page.listeners[0](SimpleNamespace(failure=failure))
                raise RuntimeError(error)
            return StepResult.next()

    class Runner(files.FileSteps, Base):
        pass
    runner = Runner()
    runner.page = page
    try:
        return asyncio.run(runner._action_goto({"value": "x"})), len(asked)
    finally:
        assert page.listeners == []


@pytest.mark.parametrize("error", ["", "Page.goto: Download is starting"])
def test_a_page_and_a_file_are_both_fine(error):
    assert run(error) == (StepResult.next(), 1)


def test_a_file_that_did_not_arrive_is_an_error(monkeypatch):
    assert run("Download is starting", problem="canceled")[0] == StepResult.stop("The file was not downloaded")
    monkeypatch.setattr(files, "FILE_SECONDS", 0.05)
    assert run("Download is starting", slow=1)[0] == StepResult.stop("The file took too long to download")


def test_other_errors_stay_errors():
    with pytest.raises(RuntimeError, match="refused"):
        run("connection refused", file=False)
