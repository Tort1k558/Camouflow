"""An action that is told late does not hide the next address of the person."""
import asyncio
from types import SimpleNamespace

from app.services.window_sync import WindowSync


def test_an_action_of_a_replaced_page_is_passed_on_but_explains_nothing_new():
    sync = WindowSync(SimpleNamespace(), {}, lambda *_: None)
    sync.active, sent = True, []
    sync._send = sent.append
    page = SimpleNamespace()
    sync._tabs = [page]
    frame = SimpleNamespace(page=page, parent_frame=None)

    async def run(late):
        task = asyncio.ensure_future(sync._pass(frame, {"kind": "key", "value": "Enter"}))
        if late:
            sync._old.add(task)
        await task
        return sync._acted
    assert asyncio.run(run(True)) == 0.0 and asyncio.run(run(False)) > 0 and [action["value"] for action in sent] == ["Enter", "Enter"]
