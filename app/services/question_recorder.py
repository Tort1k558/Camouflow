"""Recording of answers to questions of a site: "Delete this?" and "Your name?".

Without a listener the driver cancels every question at once, and the person who records sees a button that does nothing.
"""

from __future__ import annotations

import asyncio
import time

from app.services.scenario_recorder import ScenarioRecorder

# Firefox does not tell the program how a question was answered, so the page itself does while it is recorded.
QUESTION_SCRIPT = r"""
(() => {
    const page = window.wrappedJSObject;
    if (!page || window.__camouflowQuestions) return;
    window.__camouflowQuestions = true;
    const name = 'q' + Math.random().toString(36).slice(2);
    window.addEventListener(name, event => {
        event.stopImmediatePropagation();
        if (window.__camouflowRecording) window.__camouflowRecord({question: JSON.parse(event.detail)}).catch(() => {});
    }, true);
    try {
        page.eval(`(name => {
            const tell = data => window.dispatchEvent(new CustomEvent(name, {detail: JSON.stringify(data)}));
            window.confirm = new Proxy(window.confirm, {apply(real, self, args) {
                const result = Reflect.apply(real, self, args); tell({accepted: result, reply: ''}); return result; }});
            window.prompt = new Proxy(window.prompt, {apply(real, self, args) {
                const result = Reflect.apply(real, self, args); tell({accepted: result !== null, reply: result || ''}); return result; }});
        })(${JSON.stringify(name)})`);
    } catch (_) {}  // the site forbids it; the program notices the missing answer
})();
"""


class QuestionRecorder(ScenarioRecorder):
    def __init__(self, on_change=None):
        super().__init__(on_change)
        self._questions = 0  # asked by the site and not yet written down
        self._devtools = None

    async def attach(self, page):
        await self._watch_questions(page)
        await super().attach(page)

    async def stop(self):
        await super().stop()
        await self._leave_questions()

    def receive(self, source, payload, *, frame_selectors=None):
        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, dict):
            super().receive(source, payload, frame_selectors=frame_selectors)
        elif source["page"] == self.page:
            self.answered(question.get("accepted") is True, question.get("reply"))

    def _asked(self, dialog):
        """Listening is enough for the question to stay on the screen until the person answers."""
        if self.active and dialog.type in ("confirm", "prompt"):
            self._questions += 1

    def answered(self, accepted, reply=""):
        """A step with the answer goes before the action that caused the question."""
        if not self.active:
            return
        self._questions = max(0, self._questions - 1)
        self._last_action_at = time.monotonic()  # what the action opens may come only after the answer
        reply = reply if isinstance(reply, str) else ""
        if len(reply) > 10000 or "{{" in reply:
            self.warn("Template syntax in typed text needs manual review; this input was skipped.")
            reply = ""
        place = len(self.steps) - 1
        while place > 1 and self.steps[place].get("action") == "wait_for_load_state":
            place -= 1
        if place < 1:
            self.warn("An answer to the site was not recorded. Add the step before the click manually.")
            return
        if self.steps[place - 1].get("action") == "answer_dialog":
            self.warn("The site asked more than once after one action. Only the first answer was recorded.")
            return
        step = {"action": "answer_dialog", "answer": "accept" if accepted else "dismiss", "scope": "next"}
        if accepted and reply:
            step["reply"] = reply
        self._append(step)
        if self.steps[-1] is step:
            self.steps.insert(place, self.steps.pop())
            for number, item in enumerate(self.steps[1:], 1):
                item["tag"] = f"Step{number}"
            self._on_change()

    async def _watch_questions(self, page):
        page.context.on("dialog", self._asked)
        try:
            self._devtools = await page.context.new_cdp_session(page)
            await self._devtools.send("Page.enable")
        except Exception:  # Firefox
            self._devtools = None
            await page.context.add_init_script(QUESTION_SCRIPT)
            return
        kinds = []
        self._devtools.on("Page.javascriptDialogOpening", lambda event: kinds.append(event.get("type")))

        def closed(event):
            if kinds and kinds.pop() in ("confirm", "prompt"):
                self.answered(bool(event.get("result")), event.get("userInput"))
        self._devtools.on("Page.javascriptDialogClosed", closed)

    async def _leave_questions(self):
        if self._questions:
            self.warn("An answer to the site was not recorded. Add the step before the click manually.")
        if self.page is not None:
            try:
                self.page.context.remove_listener("dialog", self._asked)
            except Exception:
                pass
        if self._devtools is not None:
            try:
                await asyncio.wait_for(self._devtools.detach(), 2)
            except Exception:
                pass
            self._devtools = None
