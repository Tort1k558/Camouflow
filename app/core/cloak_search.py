"""Search from the address bar of CloakBrowser.

In place of Google it has an engine called "No Search", which turns the words into the address of a site that does
not exist. The browser guards this setting against changes from outside, so it is chosen where a person would do
it: on the settings page, once for every profile. A later choice of the person stays.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)
DONE = "camouflow-search-set"
SECONDS = 6
CHOOSE = """async () => {
  const settings = await import('chrome://settings/settings.js');
  const proxy = settings.SearchEnginesBrowserProxyImpl.getInstance();
  const all = async () => { const list = await proxy.getSearchEnginesList(); return [...list.defaults, ...list.actives, ...list.others]; };
  const current = (await all()).find(engine => engine.default);
  if (current && current.url !== 'http://%s') return 'kept';
  proxy.searchEngineEditStarted(-1);
  proxy.searchEngineEditCompleted('Google', 'google.com', 'https://www.google.com/search?q=%s', '');
  for (let tries = 0; tries < 20; tries++) {
    const google = (await all()).find(engine => engine.url.startsWith('https://www.google.com/search') && engine.canBeDefault);
    if (google) { proxy.setDefaultSearchEngine(google.modelIndex, 0, null); break; }
    await new Promise(done => setTimeout(done, 50));
  }
  for (let tries = 0; tries < 20; tries++) {
    if ((await all()).some(engine => engine.default && engine.url.startsWith('https://www.google.com/search'))) return 'set';
    await new Promise(done => setTimeout(done, 50));
  }
  return 'failed';
}"""


async def choose(context: Any, profile: Path) -> bool:
    """Returns whether the profile has a working engine; never raises."""
    mark, page = Path(profile) / DONE, None
    if mark.exists():
        return True
    try:
        page = await context.new_page()
        await page.goto("chrome://settings/search", timeout=SECONDS * 1000)
        result = await asyncio.wait_for(page.evaluate(CHOOSE), SECONDS)
        if result == "failed":
            LOGGER.warning("CloakBrowser did not take the search engine")
            return False
        mark.touch()
        return True
    except Exception as error:
        LOGGER.warning("The search engine of CloakBrowser was not set: %s", type(error).__name__)
        return False
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:
                pass
