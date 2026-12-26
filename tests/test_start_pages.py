"""Start pages: addresses as people write them, and no second tab for a site that comes back anyway."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.core import start_pages
from app.core.session_snapshot import SessionKeeper


def test_addresses_as_people_write_them():
    text = "google.com\n\n https://shop.test/a?b=1 \nFacebook::facebook.com\nhttp://localhost:8080\ngoogle.com\nVK::https://vk.com/im"
    assert start_pages.parse(text) == ["https://google.com", "https://shop.test/a?b=1", "https://facebook.com", "http://localhost:8080", "https://vk.com/im"]
    assert start_pages.parse("") == start_pages.parse(None) == []


@pytest.mark.parametrize("line", ["hello", "javascript:alert(1)", "file:///c:/x", "two words.com", "https://", "http://a.test:99999", "ftp://a.test"])
def test_other_text_is_told_with_its_line(line):
    with pytest.raises(ValueError, match="line 2"):
        start_pages.parse("google.com\n" + line)


def test_a_limit_and_foreign_settings():
    with pytest.raises(ValueError, match="20"):
        start_pages.parse("\n".join(f"a{n}.test" for n in range(21)))
    assert start_pages.stored(["a.test", 5, "javascript:x", None]) == ["https://a.test"] and start_pages.stored("a.test") == start_pages.stored(None) == []


def opened(tmp_path, saved, pages, restore=True):
    class Page:
        url = "about:blank"

        async def goto(self, url, **_):
            self.url = url

        async def bring_to_front(self):
            pass

        def on(self, *_):
            pass

    async def run():
        context = SimpleNamespace(pages=[Page()], on=lambda *_: None)

        async def new_page():
            context.pages.append(Page())
            return context.pages[-1]
        context.new_page = new_page
        keeper = SessionKeeper(tmp_path, logging.getLogger("test"), restore)
        keeper._saved_tabs, keeper.start_pages = saved, pages
        await keeper.start(context, context.pages[0])
        await asyncio.sleep(0.05)
        for task in list(keeper._tasks):
            task.cancel()
        return [page.url for page in context.pages]
    return asyncio.run(run())


def test_what_opens(tmp_path):
    pages = ["https://mail.test", "https://shop.test/orders"]
    assert opened(tmp_path, [], pages) == pages
    assert opened(tmp_path, ["https://www.shop.test/cart"], pages) == ["https://www.shop.test/cart", "https://mail.test"]
    assert opened(tmp_path, ["https://news.test"], [], restore=False) == ["about:blank"]
    assert opened(tmp_path, ["https://shop.test"], pages, restore=False) == pages  # tabs do not come back, so nothing is there
