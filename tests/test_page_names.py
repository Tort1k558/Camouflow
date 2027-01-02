"""A page must not read the name of the program among the names of its window."""
import asyncio
import re
from types import SimpleNamespace

from app.services import page_names
from app.services.element_picker import PICK_SCRIPT, START
from app.services.waiting_recorder import REST_SCRIPT, WAIT_SCRIPT, WaitingRecorder


def test_every_recording_has_names_of_its_own():
    one, two = WaitingRecorder(), WaitingRecorder()
    assert one._start != two._start and re.fullmatch(r"_[a-z]{7,11}", one._start)
    for script in (one.PAGE_SCRIPT, WAIT_SCRIPT, REST_SCRIPT):
        assert "camouflow" in script.lower() and "camouflow" not in one._hidden(script).lower()
    assert "camouflow" not in page_names.under(START, PICK_SCRIPT).lower()


def test_words_of_the_menu_do_not_bring_the_name_back():
    recorder = WaitingRecorder()
    recorder.speak({})
    assert "__camouflow" not in recorder._hidden(recorder.PAGE_SCRIPT)


def test_the_stop_leaves_neither_names_nor_scripts_for_new_pages():
    asked, taken = [], []

    class Script:
        async def __aexit__(self, *_):
            taken.append(1)

    class Frame:
        url, parent_frame = "https://a.example", None

        def is_detached(self):
            return False

        async def evaluate(self, script, *given):
            asked.append((script, given))
            await asyncio.sleep(0.01)

    async def add(_):
        return Script()

    async def main():
        nothing = lambda *_: None  # noqa: E731
        page = SimpleNamespace(main_frame=Frame(), on=nothing, remove_listener=nothing, is_closed=lambda: False,
                               context=SimpleNamespace(add_init_script=add, on=nothing, remove_listener=nothing))
        page.frames = [page.main_frame]
        recorder = WaitingRecorder()
        await recorder.attach(page)
        await recorder.stop()
        return recorder
    recorder = asyncio.run(main())
    assert taken and (page_names.FORGET, (recorder._start,)) in asked
