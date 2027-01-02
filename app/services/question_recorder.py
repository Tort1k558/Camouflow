"""Recording of what happens around a page: answers to questions of a site ("Delete this?") and other tabs.

Without a listener the driver cancels every question at once, and the person who records sees a button that does nothing.
"""

from __future__ import annotations

import asyncio
import time
from urllib.parse import urlsplit

from app.services.page_names import forget, new_start, take_back, under
from app.services.saving_menu import KINDS, Saved, with_menu
from app.services.scenario_recorder import RECORDER_SCRIPT, ScenarioRecorder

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


# What a person sees on an element: the text of a button, and a label without the choices of the list inside it.
_LABEL = "(el.labels && el.labels[0] ? el.labels[0].textContent : '') || el.getAttribute('placeholder') || '')"
_NAMED = "(el.labels && el.labels[0] ? words(el.labels[0]) : '') || el.getAttribute('placeholder') || (action === 'click' ? seen(el) : ''))"
_EMIT = "    const emit = (el, action, value = '') => {\n"
_WORDS = r"""    const words = root => {
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
        let text = '';
        while (walker.nextNode()) {
            const parent = walker.currentNode.parentElement;
            if (!parent || !parent.closest('select,textarea,button,script,style')) text += ' ' + walker.currentNode.data;
        }
        return text.trim();
    };
    const seen = el => {
        const text = (el.innerText || (el.matches('input') ? el.value : '') || el.getAttribute('title') || el.querySelector('img[alt]')?.alt || '').trim();
        return text.includes('{{') ? '' : text;
    };
"""
NAMED_SCRIPT = RECORDER_SCRIPT.replace(_LABEL, _NAMED).replace(_EMIT, _WORDS + _EMIT)
MENU_SCRIPT = with_menu(NAMED_SCRIPT)

SAME_MOMENT = 2.5  # Camoufox sometimes tells about a click a second later


class QuestionRecorder(ScenarioRecorder):
    PAGE_SCRIPT = MENU_SCRIPT  # safe to repeat; in a window of Firefox the marks may outlive the listeners

    def __init__(self, on_change=None):
        super().__init__(on_change)
        self._questions = 0  # asked by the site and not yet written down
        self._devtools = []
        self._tabs = []  # in the order in which a scenario will see them
        self._opened = {}  # when a tab came; a tab that the scenario already has is not here
        self._clicks = []
        self._by_site = set()  # tabs known to come from another page
        self._setting_up = set()
        self._saved = Saved()
        self._start = new_start()
        self._scripts = []  # what every new page gets

    def _hidden(self, script):
        return under(self._start, script)

    async def _for_new_pages(self, context, script):
        self._scripts.append(await context.add_init_script(self._hidden(script)))

    def speak(self, words):
        """The words of the menu in the language of the program; before the recording begins."""
        self._saved = Saved(words)
        self.PAGE_SCRIPT = self.PAGE_SCRIPT.replace(MENU_SCRIPT, with_menu(NAMED_SCRIPT, words))

    async def attach(self, page):
        self._tabs = [page]
        await self._watch_questions(page)
        self.page = page
        self.active = True
        await page.context.expose_binding(self._hidden("__camouflowRecord"), self._receive_event)
        await page.evaluate(self._hidden("window.__camouflowRecord({})"))
        await self._for_new_pages(page.context, self.PAGE_SCRIPT)
        for frame in page.frames:
            try:
                await frame.evaluate(self._hidden(self.PAGE_SCRIPT))
            except Exception:
                self.warn("A frame could not be instrumented; review its actions before replay.")
        page.on("framenavigated", self._frame_navigated)
        page.context.on("page", self._new_page)

    async def stop(self):
        if self._setting_up:
            await asyncio.wait(self._setting_up, timeout=SAME_MOMENT + 1)
        for page in self._tabs:
            if self.active and not page.is_closed():
                try:
                    results = await asyncio.wait_for(asyncio.gather(*[frame.evaluate(self._hidden("window.__camouflowStopRecording?.()")) for frame in page.frames],
                                                                    return_exceptions=True), timeout=2)
                    if page == self.page and any(isinstance(result, Exception) or result for result in results):
                        self.warn("Some browser events could not be delivered. Review this draft before replay.")
                except Exception:
                    self.warn("Could not flush the last browser events. Review the final steps.")
        await super().stop()
        for page in self._tabs:
            for name, listener in (("framenavigated", self._frame_navigated), ("close", self._tab_closed)):
                try:
                    page.remove_listener(name, listener)
                except Exception:
                    pass
        await self._leave_questions()
        await take_back(self._scripts)
        await self._forget()
        last = self._saved.last_step()
        self._saved = Saved()
        if last is not None:
            self._append(last)

    async def _forget(self):
        for page in self._tabs:
            if not page.is_closed():
                await forget(self._start, page.frames)

    def _new_page(self, page):
        """Instead of a warning: the scripts are already in every page of the browser, only the listeners are missing."""
        if not self.active or page in self._tabs:
            return
        self._tabs.append(page)
        self._opened[page] = time.monotonic()
        page.on("framenavigated", self._frame_navigated)
        page.on("close", self._tab_closed)
        task = asyncio.ensure_future(self._join(page))
        self._setting_up.add(task)
        task.add_done_callback(self._setting_up.discard)

    async def _join(self, page):
        """A window opened by a site may have its page before anybody listens, and it keeps the marks of the empty page before it."""
        await self._watch_page(page)
        for frame in list(page.frames):
            await self._instrument(frame)
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=15000)
        except Exception:
            pass
        for frame in list(page.frames):
            await self._instrument(frame)
        await self._came_to(page)

    def _is_own(self, page):
        """Opened by the person and not by the site. The news of a tab may come before the news of the click that opened it."""
        opened = self._opened.get(page)
        return opened is not None and page not in self._by_site and not any(opened - 5 <= click <= opened + SAME_MOMENT for click in self._clicks)

    async def _ask_origin(self, page):
        """A slow page may come long after the click. A typed address has neither an opener nor a page it came from."""
        if page not in self._opened or page in self._by_site:
            return
        try:
            if await asyncio.wait_for(page.opener(), 2) or await asyncio.wait_for(page.evaluate("document.referrer"), 2):
                self._by_site.add(page)
        except Exception:
            pass  # the time of the click decides

    async def _came_to(self, page):
        await asyncio.sleep(SAME_MOMENT)
        await self._ask_origin(page)
        if self.active and page in self._tabs and self._is_own(page):
            self._open_own(page)

    def _open_own(self, page):
        """An empty tab of the person is not a step; its first address is."""
        address = urlsplit(page.url)
        if address.scheme not in {"http", "https"}:
            return
        if address.username or address.password or "{{" in page.url:
            self.warn("A URL containing credentials or template syntax was not recorded.")
            return
        del self._opened[page]
        self._tabs.remove(page)  # the scenario opens it now, after all others
        self._tabs.append(page)
        self._append({"action": "new_tab", "url": page.url, "value": page.url})
        self.page = page

    async def _instrument(self, frame):
        """The page may be replaced at this very moment; the next one is asked a little later."""
        for pause in (0.1, 0.4, 0):
            try:
                await frame.evaluate(self._hidden(self.PAGE_SCRIPT))
                return
            except Exception:
                if not self.active or frame.is_detached():
                    return
                await asyncio.sleep(pause)
        self.warn("A frame could not be instrumented; review its actions before replay.")

    async def _frame_navigated(self, frame):
        if self.active:
            self.navigated(frame)
            await self._instrument(frame)

    def _tab_closed(self, page):
        if page not in self._tabs:
            return
        number, count = self._tabs.index(page), len(self._tabs)
        own = [tab for tab in self._tabs if self._is_own(tab)]  # a scenario does not have them
        number, count = number - sum(self._tabs.index(tab) < number for tab in own), count - len(own)
        self._tabs.remove(page)
        self._opened.pop(page, None)
        if not self.active or page in own or not self._tabs:
            return
        self._append({"action": "close_tab", "index": number, "tab_index": number, "tabs_before": count})
        self.page = self._tabs[0]

    def _go_to(self, page):
        """The person has done something in another tab."""
        if page == self.page or page not in self._tabs:
            return
        if self._is_own(page):
            self._open_own(page)
            return
        number = [tab for tab in self._tabs if not self._is_own(tab)].index(page)
        self._append({"action": "switch_tab", "index": number, "tab_index": number})
        self.page = page

    def navigated(self, frame):
        page = getattr(frame, "page", None)
        if page not in self._opened:
            super().navigated(frame)
        elif self.active and frame == page.main_frame:
            task = asyncio.ensure_future(self._came_to(page))
            self._setting_up.add(task)
            task.add_done_callback(self._setting_up.discard)

    async def _receive_event(self, source, payload):
        if isinstance(payload, dict) and (payload.get("action") or payload.get("save")):
            await self._ask_origin(source["page"])
            async with self._event_lock:
                if self.active:
                    self._go_to(source["page"])
                    if payload.get("action") in {"click", "press"}:
                        self._clicks = [*self._clicks[-20:], time.monotonic()]
        await super()._receive_event(source, payload)

    def receive(self, source, payload, *, frame_selectors=None):
        if isinstance(payload, dict) and payload.get("save"):
            self._save(source, payload, frame_selectors)
            return
        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, dict):
            super().receive(source, payload, frame_selectors=frame_selectors)
        elif source["page"] in self._tabs or source["page"] == self.page:
            self.answered(question.get("accepted") is True, question.get("reply"))

    def _save(self, source, payload, frame_selectors):
        kind, selector, sample = payload.get("save"), payload.get("selector"), payload.get("sample")
        if not self.active or source["page"] != self.page or kind not in KINDS:
            return
        if not isinstance(selector, str) or not selector or len(selector) > 2000 or "{{" in selector:
            self.warn("An unsupported selector was skipped.")
            return
        sample = sample.strip()[:60] if isinstance(sample, str) and "{{" not in sample else ""
        for step in self._saved.steps(kind, selector, sample, frame_selectors):
            self._append(step)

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
        if not await self._watch_page(page):  # Firefox
            await self._for_new_pages(page.context, QUESTION_SCRIPT)

    async def _watch_page(self, page):
        """Chromium itself tells how the person has answered. Returns False in Firefox."""
        try:
            devtools = await page.context.new_cdp_session(page)
            await devtools.send("Page.enable")
        except Exception:
            return False
        self._devtools.append(devtools)
        kinds = []
        devtools.on("Page.javascriptDialogOpening", lambda event: kinds.append(event.get("type")))

        def closed(event):
            if kinds and kinds.pop() in ("confirm", "prompt"):
                self.answered(bool(event.get("result")), event.get("userInput"))
        devtools.on("Page.javascriptDialogClosed", closed)
        return True

    async def _leave_questions(self):
        if self._questions:
            self.warn("An answer to the site was not recorded. Add the step before the click manually.")
        if self.page is not None:
            try:
                self.page.context.remove_listener("dialog", self._asked)
            except Exception:
                pass
        for devtools in self._devtools:
            try:
                await asyncio.wait_for(devtools.detach(), 2)
            except Exception:
                pass
        self._devtools.clear()
