"""Repeat in several open profiles what a person does in one of them.

Actions are repeated by meaning (press the button "Buy"), not by coordinates, so windows may have
different sizes, scales and browsers. The listener lives in a handle held by the program: nothing is
added to `window`, where a page could find it. Passwords and one-time codes are never copied.
"""

from __future__ import annotations

import asyncio
import logging
import random
import threading
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

from app.core.page_actions import click, fill, press, select_option, set_checked
from app.core.typing_text import type_text

LOGGER = logging.getLogger(__name__)
FIND_MS = 10_000
CAUSED_SECONDS = 4.0  # a page that opens this soon after an action was opened by it
REDIRECT_SECONDS = 1.0  # further addresses this soon belong to the same opening
CLOSE_SECONDS = 0.4  # long enough to tell a closed tab from a closed browser
PAUSE_SECONDS = 0.15  # letters typed meanwhile are added together
PACE = (0.03, 0.11)
PASTE = 60  # a person who adds more at once has pasted it
MAX_WAITING = 200

LISTEN = r"""() => {
    const items = [];
    let wake = null;
    const send = item => { items.push(item); if (wake) { const go = wake; wake = null; go(items.splice(0)); } };
    const quoted = value => JSON.stringify(value);
    const only = css => { try { return document.querySelectorAll(css).length === 1; } catch (_) { return false; } };
    const path = el => {
        const parts = [];
        for (let node = el; node && node.nodeType === 1 && parts.length < 12; node = node.parentElement) {
            const tag = node.tagName.toLowerCase();
            if (node.id && only('[id=' + quoted(node.id) + ']')) { parts.unshift('[id=' + quoted(node.id) + ']'); break; }
            const same = node.parentElement ? [...node.parentElement.children].filter(x => x.tagName === node.tagName) : [node];
            parts.unshift(same.length > 1 ? tag + ':nth-of-type(' + (same.indexOf(node) + 1) + ')' : tag);
        }
        return parts.join(' > ');
    };
    const target = el => {
        const tag = el.tagName.toLowerCase(), found = [];
        for (const name of ['data-testid', 'id', 'name', 'aria-label', 'placeholder', 'title']) {
            const value = el.getAttribute(name);
            if (value && value.length < 200 && only(tag + '[' + name + '=' + quoted(value) + ']')) found.push(tag + '[' + name + '=' + quoted(value) + ']');
        }
        if (el.matches('button,a,[role="button"],[role="link"],[role="tab"],[role="menuitem"]')) {
            const text = el.textContent.trim().replace(/\s+/g, ' ');
            if (text && text.length <= 100 && [...document.querySelectorAll(tag)].filter(x => x.textContent.trim().replace(/\s+/g, ' ') === text).length === 1) found.push(tag + ':text-is(' + quoted(text) + ')');
        }
        found.push(path(el));
        return found;
    };
    const secret = el => el.type === 'password' || /password|one-time-code|cc-number|cc-csc/i.test(el.getAttribute('autocomplete') || '');
    const name = el => (el.getAttribute('aria-label') || (el.labels && el.labels[0] ? el.labels[0].textContent : '') || el.getAttribute('placeholder') || el.textContent || el.getAttribute('name') || '').trim().replace(/\s+/g, ' ').slice(0, 60);
    // Where a text of its own can be typed in every profile; never a password.
    const field = el => secret(el) ? '' : el.isContentEditable ? 'edit' : el.matches('textarea,input:not([type]),input[type="text"],input[type="search"],input[type="email"],input[type="url"],input[type="tel"],input[type="number"]') ? 'type' : '';
    const emit = (el, kind, value) => send(secret(el) && kind === 'type' ? {kind: 'secret', name: name(el)} : {kind, targets: target(el), value, name: name(el), field: field(el), coded: name(el) === (el.getAttribute('name') || '')});
    let entered = 0;
    const on = (type, work) => document.addEventListener(type, event => { if (event.isTrusted) work(event); }, true);
    on('click', event => {
        if (event.button !== 0 || !(event.target instanceof Element)) return;
        if (event.detail === 0 && performance.now() - entered < 1000) return;  // the click a browser makes for Enter
        const label = event.target.closest('label');
        if (label && label.control && !event.target.closest('a,button')) return;  // the control reports itself
        const el = event.target.closest('button,a,input,textarea,select,summary,[role],[onclick],[tabindex]') || event.target;
        if (el.matches('select,option,input[type="checkbox"],input[type="radio"],input[type="file"]')) return;
        emit(el, 'click', '');
    });
    on('input', event => {
        const el = event.target;
        if (el.isContentEditable) emit(el, 'edit', el.innerText);
        else if (el.matches('textarea,input:not([type="checkbox"]):not([type="radio"]):not([type="file"])')) emit(el, 'type', el.value);
    });
    on('change', event => {
        const el = event.target;
        if (el.matches('select')) emit(el, 'choose', [...el.selectedOptions].map(option => option.value));
        else if (el.matches('input[type="checkbox"],input[type="radio"]')) emit(el, 'check', el.checked);
        else if (el.matches('input[type="file"]')) send({kind: 'file', name: name(el)});
    });
    on('keydown', event => {
        if (['Enter', 'Escape', 'Tab'].includes(event.key) && !event.ctrlKey && !event.altKey && !event.metaKey && event.target instanceof Element && event.target !== document.body) {
            if (event.key === 'Enter') { if (event.target.matches('textarea,button,a') || event.target.isContentEditable) return; entered = performance.now(); }
            emit(event.target, 'key', (event.shiftKey ? 'Shift+' : '') + event.key);
        }
    });
    let timer = 0;
    addEventListener('scroll', event => {
        if (!event.isTrusted || event.target !== document) return;
        clearTimeout(timer);
        timer = setTimeout(() => { const all = document.documentElement.scrollHeight - innerHeight; send({kind: 'scroll', value: all > 0 ? scrollY / all : 0}); }, 200);
    }, true);
    return {next: () => new Promise(done => items.length ? done(items.splice(0)) : wake = done)};
}"""


def web(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and not parts.username and not parts.password


class Follower:
    """One profile that repeats. Everything here runs in the event loop of its browser."""

    def __init__(self, name: str, browser: Any, report: Callable[[str, str], None], switched: Callable[[], None] = lambda: None) -> None:
        self.name, self.browser, self._report, self._switched = name, browser, report, switched
        self._shown: Any = None  # the tab in front; None when unknown
        self._tabs: List[Any] = []  # in the order of the leading browser
        self._queue: Optional[asyncio.Queue] = None
        self._task: Optional[asyncio.Task] = None
        self.done = self.failed = 0

    async def start(self, addresses: List[str]) -> None:
        """Take the first tabs in order and open those that the leading browser has in addition."""
        context = self.browser.context
        self._tabs = [page for page in context.pages if not page.is_closed()][:len(addresses)]
        for address in addresses[len(self._tabs):]:
            page = await context.new_page()
            self._tabs.append(page)
            if web(address):
                try:
                    await page.goto(address, wait_until="commit", timeout=10_000)
                except Exception:
                    self._report(self.name, "The page did not open")
        context.on("page", self._opened)
        self._queue = asyncio.Queue()
        self._task = asyncio.ensure_future(self._work())

    async def add(self, action: Dict[str, Any]) -> None:
        if self._queue is None:
            return
        if self._queue.qsize() >= MAX_WAITING:
            self._report(self.name, "Too far behind; some actions were skipped")
            return
        self._queue.put_nowait(action)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
            self.browser.context.remove_listener("page", self._opened)

    def _opened(self, page: Any) -> None:
        # It comes to the front by itself, so the known tab is no longer there.
        if page not in self._tabs:
            self._tabs.append(page)
        self._shown = None

    async def _work(self) -> None:
        while True:
            action = await self._queue.get()
            action = await self._latest_text(action)
            try:
                await asyncio.sleep(random.uniform(0.05, 0.35))
                await self._apply(action)
                self.done += 1
                self._report(self.name, "")
            except asyncio.CancelledError:
                raise
            except Exception as error:
                self.failed += 1
                LOGGER.info("Synchronizing %s: %s failed: %s", self.name, action["kind"], type(error).__name__)
                self._report(self.name, self._words(action))

    async def _latest_text(self, action: Dict[str, Any]) -> Dict[str, Any]:
        """Only the last text of a field matters; the rest of the typing follows while the person goes on."""
        if action["kind"] not in ("type", "edit"):
            return action
        until = time.monotonic() + PAUSE_SECONDS
        while time.monotonic() < until:
            if self._queue.empty():
                await asyncio.sleep(0.03)
                continue
            following = self._queue._queue[0]
            if any(following.get(key) != action.get(key) for key in ("kind", "targets", "tab", "frame")):
                break
            action = self._queue.get_nowait()
        return action

    @staticmethod
    def _words(action: Dict[str, Any]) -> str:
        if action["kind"] == "goto":
            return "The page did not open"
        return f"Not found on the page: {action['name']}" if action.get("name") else "The element was not found on the page"

    async def _tab(self, number: int) -> Any:
        end = time.monotonic() + FIND_MS / 1000
        while True:
            if number < len(self._tabs):
                if self._tabs[number].is_closed():
                    raise LookupError("closed tab")
                return self._tabs[number]
            if time.monotonic() > end:
                raise LookupError("tab")
            await asyncio.sleep(0.1)

    async def _show(self, page: Any) -> None:
        """Clicks into a tab in the background are lost without an error in some browsers."""
        pages = self.browser.context.pages
        if page is not self._shown and len(pages) > 1:
            await page.bring_to_front()
            self._switched()
        self._shown = page

    async def _apply(self, action: Dict[str, Any]) -> None:
        kind = action["kind"]
        if kind == "open":
            page = await self.browser.context.new_page()
            if web(action["value"]):
                await page.goto(action["value"], wait_until="domcontentloaded", timeout=45_000)
            self._shown = page
            return
        page = await self._tab(action["tab"])
        if kind == "close":
            self._tabs.remove(page)
            self._shown = None
            if any(not other.is_closed() for other in self._tabs):
                await page.close()
            return
        await self._show(page)
        if kind == "goto":
            if page.url == action["value"]:
                return  # the same action has already led here
            await page.goto(action["value"], wait_until="domcontentloaded", timeout=45_000)
            return
        if kind == "scroll":
            await page.evaluate("part => scrollTo({top: part * (document.documentElement.scrollHeight - innerHeight), behavior: 'smooth'})", action["value"])
            return
        if kind in ("type", "edit"):
            await self.fill_in(page, action)
            return
        element = await self._find(page, action)
        if kind == "click":
            await click(element, timeout=FIND_MS)
        elif kind == "choose":
            await select_option(element, action["value"], timeout=FIND_MS)
        elif kind == "check":
            await set_checked(element, action["value"], timeout=FIND_MS)
        elif kind == "key":
            await press(element, action["value"], timeout=FIND_MS)

    async def fill_in(self, page: Any, action: Dict[str, Any]) -> None:
        element = await self._find(page, action)
        if action["kind"] == "type":
            await type_text(element, action["value"], PACE, PASTE, timeout=FIND_MS)
        else:
            await fill(element, action["value"], timeout=FIND_MS)

    async def _find(self, page: Any, action: Dict[str, Any]) -> Any:
        """The first description that matches exactly one element; pages may load more slowly here."""
        end = time.monotonic() + FIND_MS / 1000
        while True:
            place = page
            for selector in action["frame"]:
                place = place.frame_locator(selector)
            for selector in action["targets"]:
                found = place.locator(selector)
                try:
                    if await found.count() == 1:
                        return found
                except Exception:
                    continue  # the page is being replaced
            if time.monotonic() > end:
                raise LookupError("element")
            await asyncio.sleep(0.15)


class WindowSync:
    """Watches the leading profile and passes its actions on. Safe to call from any thread."""

    def __init__(self, lead: Any, followers: Dict[str, Any], report: Callable[[str, str], None], note: Callable[[str], None] = lambda text: None) -> None:
        self._lead, self._report, self._note = lead, report, note
        self.followers = {name: Follower(name, browser, report, self._refocus) for name, browser in followers.items()}
        self.active = False
        self._tabs: List[Any] = []
        self._tasks: Dict[Any, asyncio.Task] = {}
        self._old: set = set()  # listeners of replaced documents that may still hold the last action
        self._acted = 0.0
        self._loaded = 0.0
        self._held: Optional[List[Dict[str, Any]]] = None  # actions made while a closed tab is being judged
        self._current: Any = None  # the tab in which the person acts
        self._field: Optional[Dict[str, Any]] = None  # the field that the person has entered last
        self._typing: Optional[List[str]] = None  # this field of the leading browser is filled by the program now

    @staticmethod
    def _call(browser: Any, work: Any, timeout: float = 15) -> None:
        asyncio.run_coroutine_threadsafe(work, browser.loop).result(timeout)

    def start(self) -> None:
        self.active = True
        try:
            addresses = [page.url for page in self._lead.context.pages if not page.is_closed()]
            for follower in self.followers.values():
                self._call(follower.browser, follower.start(addresses), 15 + 12 * len(addresses))
            self._call(self._lead, self._watch())
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        """Returns after nothing more will be repeated. A closed browser has nothing to stop."""
        self.active = False
        workers = [threading.Thread(target=self._quietly, args=(browser, work), daemon=True)
                   for browser, work in [(self._lead, self._unwatch)] + [(follower.browser, follower.stop) for follower in list(self.followers.values())]]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(8)

    def _quietly(self, browser: Any, work: Callable[[], Any]) -> None:
        if browser.loop is None or not browser.loop.is_running():
            return
        try:
            self._call(browser, work(), 6)
        except Exception as error:
            LOGGER.info("Synchronizing stopped with %s", type(error).__name__)

    @property
    def field(self) -> str:
        """The name of the field that waits for texts, or nothing."""
        if self._field is None:
            return ""
        return "?" if self._field.get("coded") or not self._field["name"] else self._field["name"]  # a name from the code of the page tells a person nothing

    def each(self, own: str, texts: Dict[str, str]) -> bool:
        """Every profile gets a text of its own in the field that the person has entered last."""
        field = self._field
        if not self.active or field is None:
            return False
        for name, text in texts.items():
            follower = self.followers.get(name)
            if follower is not None and follower.browser.loop is not None and follower.browser.loop.is_running():
                asyncio.run_coroutine_threadsafe(follower.add({**field, "value": text}), follower.browser.loop)

        async def here() -> None:
            self._typing = field["targets"]
            try:
                await Follower("", self._lead, self._report).fill_in(self._tabs[field["tab"]], {**field, "value": own})
                await asyncio.sleep(0.8)  # the listener tells a little later
            except Exception as error:
                LOGGER.info("The text of the leading profile was not typed: %s", type(error).__name__)
                self._note("The text was not typed in the leading profile. Type it yourself")
            finally:
                self._typing = None
        asyncio.run_coroutine_threadsafe(here(), self._lead.loop)
        return True

    def _refocus(self) -> None:
        """Showing a tab may raise the window of a follower; the person goes on in the leading one."""
        async def back() -> None:
            await asyncio.sleep(0.3)
            if self.active and self._current is not None and not self._current.is_closed():
                await self._current.bring_to_front()
        loop = self._lead.loop
        if self.active and loop is not None and loop.is_running():
            asyncio.run_coroutine_threadsafe(back(), loop)

    # In the event loop of the leading browser.

    async def _watch(self) -> None:
        context = self._lead.context
        context.on("page", self._opened)
        self._tabs = [page for page in context.pages if not page.is_closed()]
        for page in self._tabs:
            self._follow(page)

    async def _unwatch(self) -> None:
        self._lead.context.remove_listener("page", self._opened)
        for page in self._tabs:
            page.remove_listener("framenavigated", self._navigated)
            page.remove_listener("frameattached", self._listen)
            page.remove_listener("close", self._closed)
        tasks = [*self._tasks.values(), *self._old]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        self._old.clear()

    def _follow(self, page: Any) -> None:
        page.on("framenavigated", self._navigated)
        page.on("frameattached", self._listen)
        page.on("close", self._closed)
        for frame in page.frames:
            self._listen(frame)

    def _opened(self, page: Any) -> None:
        if not self.active:
            return
        self._tabs.append(page)
        self._follow(page)
        if time.monotonic() - self._acted > CAUSED_SECONDS:
            self._send({"kind": "open", "value": page.url, "tab": len(self._tabs) - 1, "frame": []})

    def _closed(self, page: Any) -> None:
        if not self.active or page not in self._tabs:
            return
        number = self._tabs.index(page)
        del self._tabs[number]
        action = {"kind": "close", "value": "", "tab": number, "frame": []}
        if self._held is not None:
            self._held.append(action)
            return
        self._held = [action]

        async def decide() -> None:
            await asyncio.sleep(CLOSE_SECONDS)
            held, self._held = self._held or [], None
            if self._tabs:  # otherwise the browser itself was closed; the others stay open
                for one in held:
                    self._send(one)
        self._tasks[page] = asyncio.ensure_future(decide())

    def _navigated(self, frame: Any) -> None:
        if not self.active:
            return
        # Firefox does not always say that the document of a frame is gone, so listen to the new one at once.
        before = self._tasks.pop(frame, None)
        if before is not None:
            self._old.add(before)
            before.add_done_callback(self._old.discard)
        self._listen(frame)
        if frame.parent_frame is not None:
            return
        self._field = None  # another page has other fields
        # A page opened by an action opens in the other profiles by the same action. Only the first one:
        # a person may type an address right after a click.
        now, caused = time.monotonic(), False
        if now - self._acted <= CAUSED_SECONDS:
            self._acted, self._loaded, caused = 0.0, now, True
        elif now - self._loaded <= REDIRECT_SECONDS:
            self._loaded, caused = now, True
        if not caused and web(frame.url) and frame.page in self._tabs:
            self._send({"kind": "goto", "value": frame.url, "tab": self._number(frame.page), "frame": []})

    def _number(self, page: Any) -> int:
        return self._tabs.index(page)

    def _listen(self, frame: Any) -> None:
        if self.active and frame not in self._tasks:
            self._tasks[frame] = asyncio.ensure_future(self._hear(frame))

    async def _hear(self, frame: Any) -> None:
        me = asyncio.current_task()
        try:
            while self.active and self._tasks.get(frame) is me and not frame.is_detached() and not frame.page.is_closed():
                try:
                    listener = await frame.evaluate_handle(LISTEN)
                    while self.active and self._tasks.get(frame) is me:
                        for item in await listener.evaluate("listener => listener.next()"):
                            await self._pass(frame, item)
                except asyncio.CancelledError:
                    raise
                except Exception:  # the document was replaced; listen to the new one
                    await asyncio.sleep(0.03)
        finally:
            if self._tasks.get(frame) is me:
                del self._tasks[frame]

    async def _pass(self, frame: Any, item: Any) -> None:
        if not self.active or not isinstance(item, dict):
            return
        if self._typing is not None and item.get("targets") == self._typing and item.get("kind") in ("click", "type", "edit"):
            return  # a text of the leading profile only
        if item.get("kind") == "secret":
            self._field = None
            self._note("Passwords and codes are not copied. Enter them in each profile")
            return
        if item.get("kind") == "file":
            self._note("Chosen files are not copied. Choose them in each profile")
            return
        # Firefox may tell about the last action of a page after the next page has come. That action has already
        # led there; taken for a new one, it would hide the next address that the person types.
        if item["kind"] != "scroll" and asyncio.current_task() not in self._old:
            self._acted = time.monotonic()
        self._current = frame.page
        places: List[str] = []
        inner = frame
        while inner.parent_frame is not None and len(places) < 6:
            holder = await inner.frame_element()
            places.insert(0, await holder.evaluate("""el => { for (const name of ['id', 'name', 'title']) { const value = el.getAttribute(name), css = 'iframe[' + name + '=' + JSON.stringify(value) + ']';
                if (value && document.querySelectorAll(css).length === 1) return css; } return 'iframe >> nth=' + [...document.querySelectorAll('iframe')].indexOf(el); }"""))
            inner = inner.parent_frame
        if item["kind"] == "scroll" and places:
            return
        field = item.pop("field", "")
        action = {"targets": [], "name": "", "value": "", **item, "tab": self._number(frame.page), "frame": places}
        if item["kind"] in ("click", "type", "edit", "choose", "check"):
            self._field = {**action, "kind": field, "value": ""} if field else None
        self._send(action)

    def _send(self, action: Dict[str, Any]) -> None:
        if self._held is not None:
            self._held.append(action)
            return
        for follower in list(self.followers.values()):
            loop = follower.browser.loop
            if loop is not None and loop.is_running():
                asyncio.run_coroutine_threadsafe(follower.add(dict(action)), loop)
            else:
                self._report(follower.name, "The browser is closed")
