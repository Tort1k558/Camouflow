"""Show on the page: the browser of a profile opens, the person clicks, the program gets the selector."""

from __future__ import annotations

import asyncio
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from app.services.element_picker import START, pick
from app.services.page_names import under
from app.ui.bridge.background import later
from app.ui.bridge.recorder import full_address


class PickerBridge(QObject):
    changed = pyqtSignal()
    picked = pyqtSignal(str, str, str)  # for which field, the selector, the text of the element
    uiCall = pyqtSignal(object)

    def __init__(self, state: Any, profiles: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self._state, self._profiles = state, profiles
        self._job: dict = {}
        self._choice: Any = None  # the choice that goes on in the browser
        self.uiCall.connect(lambda call: call())
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._opened)

    @pyqtProperty(str, notify=changed)
    def busyWith(self) -> str:  # noqa: N802
        return self._job.get("field", "")

    @pyqtSlot(str, result=bool)
    def isOpen(self, profile: str) -> bool:  # noqa: N802
        browser = self._profiles._live_browsers.get(profile)
        return browser is not None and browser.ready

    @pyqtSlot(result=str)
    def openProfile(self) -> str:  # noqa: N802
        """The page that the person looks at now is the most likely one."""
        return next((name for name, browser in self._profiles._live_browsers.items() if browser.ready), "")

    @pyqtSlot(str, str, str, "QVariantMap")
    def start(self, field: str, profile: str, address: str, words: dict) -> None:
        if self._job:
            return
        try:
            address = full_address(address) if address.strip() else ""
        except ValueError as error:
            self._state.notify(str(error))
            return
        live = self._profiles._live_browsers.get(profile)
        if not profile or not live and not address:
            self._state.notify("Enter the address of the page first" if profile else "Choose a profile")
            return
        self._job = {"field": field, "profile": profile, "address": address, "words": {str(k): str(v) for k, v in dict(words).items()}, "own": live is None}
        self.changed.emit()
        if live is None:
            self._profiles.startProfile(profile)
        self._timer.start()

    def _opened(self) -> None:
        """The usual opening does the rest: the proxy, the lock of a team, the question about a common IP."""
        name = self._job.get("profile", "")
        browser = self._profiles._live_browsers.get(name)
        if browser is not None and browser.ready:
            self._timer.stop()
            future = asyncio.run_coroutine_threadsafe(self._choose(browser, dict(self._job)), browser.loop)
            self._choice = future
            browser.add_close_callback(future.cancel)
            later(self.uiCall.emit, lambda: self._wait(future), self._done, self._failed)
        elif browser is None and name not in self._profiles._pending_starts and name not in self._profiles._start_waiting:
            self._timer.stop()  # refused; the program has told why
            self._end()

    @staticmethod
    def _wait(future: Any) -> Any:
        try:
            return future.result()
        except BaseException as error:
            if type(error).__name__ == "CancelledError":
                return None  # the browser was closed: the person has changed their mind
            raise

    @staticmethod
    async def _choose(browser: Any, job: dict) -> Any:
        page = browser.page
        if job["address"]:
            if not job["own"]:
                page = await browser.context.new_page()  # what the person has open stays as it is
            try:
                await page.goto(job["address"], wait_until="domcontentloaded")
            except Exception as error:
                if "ERR_BLOCKED_BY_CLIENT" not in str(error):  # Chrome asks about a site without HTTPS; the answer opens it
                    raise
        elif page is None or page.is_closed():
            page = [item for item in browser.context.pages if not item.is_closed()][-1]
        await page.bring_to_front()
        try:
            return await pick(page, job["words"])
        finally:
            if job["address"] and not job["own"] and not page.is_closed():
                await page.close()

    def _done(self, result: Any) -> None:
        field = self._job.get("field", "")
        self._end()
        if result:
            self.picked.emit(field, result["selector"], result["text"])

    def _failed(self, text: str) -> None:
        self._end()
        self._state.notify(f"The element was not chosen: {text}")

    def _end(self) -> None:
        job, self._job, self._choice = self._job, {}, None
        self.changed.emit()
        if job.get("own") and job["profile"] in self._profiles._live_browsers:
            self._profiles.stopProfile(job["profile"])

    @pyqtSlot()
    def cancel(self) -> None:
        name = self._job.get("profile", "")
        browser = self._profiles._live_browsers.get(name)
        if self._choice is not None and browser is not None and browser.loop is not None:
            asyncio.run_coroutine_threadsafe(self._leave(browser, self._choice), browser.loop)
        elif self._job:
            self._timer.stop()
            self._end()

    @staticmethod
    async def _leave(browser: Any, choice: Any) -> None:
        for page in browser.context.pages:
            try:
                await asyncio.wait_for(page.evaluate(under(START, "window.__camouflowPick && window.__camouflowPick(null)")), 1)
            except Exception:
                pass
        choice.cancel()  # the page may still be loading, and then there was nobody to tell
