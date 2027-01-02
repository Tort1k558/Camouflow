import asyncio
import re
from types import SimpleNamespace

from app.services.waiting_recorder import REST_SCRIPT, WAIT_SCRIPT, WaitingRecorder
from app.ui.bridge.recorder import RECORDERS


def click(name):
    return {"action": "click", "selector": "#" + name}


class Frame:
    url, parent_frame = "https://shop.test/next", None

    def __init__(self, answers, rest=()):
        self.answers, self.rest = list(answers), list(rest)

    def is_detached(self):
        return False

    async def evaluate(self, script, *_):
        script = re.sub(r"window\._[a-z]{7,11}(?=[A-Z])", "window.__camouflow", script)  # each recording has names of its own
        if script == WAIT_SCRIPT:
            if not self.answers:
                await asyncio.Event().wait()
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return self.rest if script == REST_SCRIPT else None


class Page:
    def __init__(self, frame):
        async def add_init_script(script):
            pass
        self.main_frame, self.frames = frame, [frame]
        self.context = SimpleNamespace(add_init_script=add_init_script, on=lambda *a: None, remove_listener=lambda *a: None)

    def on(self, *args):
        pass

    remove_listener = on

    def is_closed(self):
        return False


def test_actions_survive_a_replaced_page_and_the_stop():
    async def main():
        frame = Frame([[click("one")], RuntimeError("Execution context was destroyed"), [click("two")]], rest=[click("three")])
        recorder = WaitingRecorder()
        await recorder.attach(Page(frame))
        await asyncio.sleep(0.1)
        await recorder.stop()
        return recorder
    recorder = asyncio.run(main())
    assert [step["selector"] for step in recorder.steps[1:]] == ["#one", "#two", "#three"]
    assert not recorder.active and not recorder._listeners


def test_click_is_written_before_the_page_it_opens():
    async def main():
        frame = Frame([[click("next")]])
        recorder = WaitingRecorder()
        page = Page(frame)
        recorder.page, recorder.active = page, True
        navigation = asyncio.ensure_future(recorder._frame_navigated(frame))
        await asyncio.sleep(0)
        recorder._listen_to(frame)
        await navigation
        await recorder.stop()
        return [step["action"] for step in recorder.steps[1:]]
    assert asyncio.run(main()) == ["click", "wait_for_load_state"]


def test_only_cloakbrowser_uses_it():
    assert [name for name, kind in RECORDERS.items() if kind is WaitingRecorder] == ["cloakbrowser"]
