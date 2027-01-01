import asyncio
import random
from pathlib import Path
from typing import Dict

from app.services.site_visits import visit, with_pictures_again, without_pictures

from .base import StepResult
from .data import keep_run_result


class VisitSteps:
    async def _action_visit_sites(self, step: Dict) -> StepResult:
        """A site that does not open is skipped; the run fails only when none has opened."""
        sites = [str(site) for site in step.get("sites") or []]
        if not sites:
            return StepResult.stop("Enter at least one site")
        random.shuffle(sites)  # profiles do not walk one after another in the same order
        low, high = float(step.get("from_seconds") or 5), float(step.get("to_seconds") or 12)
        canceled = lambda: bool(self._cancel_event and self._cancel_event.is_set())  # noqa: E731
        if step.get("light"):
            await self.page.route("**/*", without_pictures)
        try:
            return await self._walk(sites, low, high, canceled)
        finally:
            if step.get("light") and not self.page.is_closed():
                await with_pictures_again(self.page)

    async def _walk(self, sites, low, high, canceled) -> StepResult:
        opened = 0
        for number, site in enumerate(sites, start=1):
            if canceled():
                break
            try:
                await visit(self.page, site, random.uniform(low, high), canceled, asyncio.sleep)
                opened, outcome = opened + 1, "OK"
            except Exception as error:
                if self.page.is_closed():
                    return StepResult.stop("The browser was closed")
                outcome = "skipped: " + str(error).split("\n")[0][:200]
            self.logger.info("Site %s of %s, %s: %s", number, len(sites), site, outcome)
            keep_run_result(self, Path("visited-sites.txt"), f"{site}\t{outcome}")
        if not opened and not canceled():
            return StepResult.stop("None of the sites opened. Check the proxy of the profile")
        return StepResult.next()
