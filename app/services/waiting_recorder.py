"""Recording for browsers that hide the page-to-program channel, such as CloakBrowser.

The program keeps one unanswered question open in every frame, and the page answers it at the
moment of an action. The answer leaves before a click can replace the page.
"""

from __future__ import annotations

import asyncio

from app.services.question_recorder import QuestionRecorder
from app.services.scenario_recorder import RECORDER_SCRIPT

QUEUE_SCRIPT = r"""
(() => {
    if (window.__camouflowQueue) return;
    const queue = window.__camouflowQueue = {items: [], wake: null};
    window.__camouflowRecord = async payload => {
        queue.items.push(payload);
        const wake = queue.wake;
        queue.wake = null;
        if (wake) wake(queue.items.splice(0));
    };
})();
"""
WAIT_SCRIPT = """() => new Promise(done => {
    const queue = window.__camouflowQueue;
    if (!queue) setTimeout(() => done([]), 100);
    else if (queue.items.length) done(queue.items.splice(0));
    else queue.wake = done;
})"""
REST_SCRIPT = "() => window.__camouflowQueue ? window.__camouflowQueue.items.splice(0) : []"
SETTLE = 0.15


class WaitingRecorder(QuestionRecorder):
    def __init__(self, on_change=None):
        super().__init__(on_change)
        self._listeners = {}

    async def attach(self, page):
        self.page = page
        self.active = True
        await self._watch_questions(page)
        await page.context.add_init_script(QUEUE_SCRIPT + RECORDER_SCRIPT)
        for frame in page.frames:
            try:
                await frame.evaluate(QUEUE_SCRIPT + RECORDER_SCRIPT)
            except Exception:
                self.warn("A frame could not be instrumented; review its actions before replay.")
            self._listen_to(frame)
        page.on("frameattached", self._listen_to)
        page.on("framenavigated", self._frame_navigated)
        page.context.on("page", self._new_page)

    def _listen_to(self, frame):
        if self.active and frame not in self._listeners:
            self._listeners[frame] = asyncio.ensure_future(self._listen(frame))

    async def _listen(self, frame):
        while self.active and not frame.is_detached():
            try:
                await self._take(frame, await frame.evaluate(WAIT_SCRIPT))
            except Exception:  # the document was replaced; ask the new one
                await asyncio.sleep(0.02)
        self._listeners.pop(frame, None)

    async def _take(self, frame, payloads):
        for payload in payloads if isinstance(payloads, list) else []:
            await self._receive_event({"page": self.page, "frame": frame}, payload)

    async def _frame_navigated(self, frame):
        # The click that caused this navigation must be written down first.
        await asyncio.sleep(SETTLE)
        if not self.active:
            return
        self.navigated(frame)
        try:
            await frame.evaluate(QUEUE_SCRIPT + "if (!window.__camouflowRecording) {" + RECORDER_SCRIPT + "}")
        except Exception:
            if self.active and not frame.is_detached():
                self.warn("A frame could not be instrumented; review its actions before replay.")

    async def stop(self):
        if self.active and self.page is not None and not self.page.is_closed():
            await asyncio.sleep(SETTLE)
            for frame in self.page.frames:
                try:
                    await self._take(frame, await asyncio.wait_for(frame.evaluate(REST_SCRIPT), timeout=2))
                except Exception:
                    self.warn("Could not flush the last browser events. Review the final steps.")
        await super().stop()
        listeners = list(self._listeners.values())
        for listener in listeners:
            listener.cancel()
        await asyncio.gather(*listeners, return_exceptions=True)
        self._listeners.clear()
        if self.page is not None:
            self.page.remove_listener("frameattached", self._listen_to)
