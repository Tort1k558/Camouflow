"""Walking over sites: addresses, order, failures and cancelling."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from app.services import site_visits
from app.services.steps import visits


def test_addresses():
    assert site_visits.addresses("example.com\n\n http://a.example/x?y=1 \nexample.com\n127.0.0.1:8000") == ["https://example.com", "http://a.example/x?y=1", "https://127.0.0.1:8000"]


@pytest.mark.parametrize("text, words", [("", "at least one"), ("a.example\nfile:///c:/x", "Line 2"), ("two words.example", "Line 1"), ("https://user:pw@a.example", "Line 1"), ("word", "Line 1"), ("\n".join(f"s{n}.example" for n in range(101)), "Up to 100")])
def test_wrong_addresses(text, words):
    with pytest.raises(ValueError, match=words):
        site_visits.addresses(text)


def test_time_estimate():
    assert site_visits.minutes(1, "quick") == 1 and site_visits.minutes(20, "normal") == 10


@pytest.fixture
def run(monkeypatch):
    log = []

    class Page:
        closed = False
        mouse = SimpleNamespace(wheel=None)

        async def goto(self, site, **_):
            log.append(site)
            if "bad" in site:
                raise RuntimeError("net::ERR_NAME\nCall log")

        def is_closed(self):
            return self.closed

    async def wheel(x, y):
        log.append("scroll")

    async def sleep(_):
        pass
    page = Page()
    page.mouse = SimpleNamespace(wheel=wheel)
    kept = []
    monkeypatch.setattr(visits.asyncio, "sleep", sleep)
    monkeypatch.setattr(visits, "keep_run_result", lambda run, name, line: kept.append(line))
    canceled = SimpleNamespace(is_set=lambda: run.canceled)
    fake = SimpleNamespace(page=page, _cancel_event=canceled, logger=logging.getLogger("test"))

    fake._walk = lambda *a: visits.VisitSteps._walk(fake, *a)

    async def route(pattern, handler):
        log.append("light")

    async def unroute(pattern, handler):
        log.append("all")
    page.route, page.unroute = route, unroute

    def go(*sites, light=False):
        step = site_visits.steps(list(sites), "quick", light)[1]
        return asyncio.run(visits.VisitSteps._action_visit_sites(fake, step))
    run = SimpleNamespace(go=go, log=log, kept=kept, page=page, canceled=False)
    return run


def test_a_site_that_does_not_open_is_skipped_and_named(run):
    assert run.go("https://a.example", "https://bad.example", "https://b.example").status == "next"
    assert {line for line in run.log if line != "scroll"} == {"https://a.example", "https://bad.example", "https://b.example"} and "scroll" in run.log
    assert sorted(run.kept)[1] == "https://b.example\tOK" and "https://bad.example\tskipped: net::ERR_NAME" in run.kept


def test_failure_only_when_nothing_opened(run):
    assert "None of the sites" in run.go("https://bad.example").stop_reason
    run.page.closed = True
    assert "closed" in run.go("https://bad.example", "https://a.example").stop_reason


def test_cancelling_stops_the_walk(run):
    run.canceled = True
    assert run.go("https://a.example").status == "next" and run.log == []


def test_pictures_are_blocked_only_during_the_walk(run):
    run.go("https://a.example", light=True)
    assert run.log[0] == "light" and run.log[-1] == "all"
    run.log.clear()
    run.go("https://a.example")
    assert not {"light", "all"} & set(run.log)


@pytest.mark.parametrize("kind, answer", [("image", "abort"), ("media", "abort"), ("document", "fallback"), ("script", "fallback")])
def test_what_is_not_loaded(kind, answer):
    done = []

    async def note(name):
        done.append(name)
    route = SimpleNamespace(request=SimpleNamespace(resource_type=kind), abort=lambda: note("abort"), fallback=lambda: note("fallback"))
    asyncio.run(site_visits.without_pictures(route))
    assert done == [answer]


def test_examples_are_addresses_and_differ():
    from app.services import site_visits as subject
    for language in ("ru", "en", "other"):
        lists = [subject.examples(language) for _ in range(30)]
        assert all(len(set(found)) == subject.EXAMPLES_AT_ONCE == len(subject.addresses("\n".join(found))) for found in lists) and len({tuple(found) for found in lists}) > 5
    assert set(subject.examples("ru")) <= set(subject.EXAMPLES["ru"])


@pytest.mark.parametrize("answer", ["never", "error", "at once"])
def test_a_browser_that_does_not_confirm_does_not_hold_the_run(answer):
    async def unroute(*_):
        if answer == "never":
            await asyncio.Event().wait()
        if answer == "error":
            raise RuntimeError("closed")

    async def run():
        await asyncio.wait_for(site_visits.with_pictures_again(SimpleNamespace(unroute=unroute), 0.05), 2)
    asyncio.run(run())


@pytest.mark.parametrize("errors, opened, asked", [([], True, 1), (["interrupted by another navigation"], True, 2), (["interrupted by another navigation"] * 3, False, 3), (["net::ERR_CONNECTION_REFUSED"], False, 1)])
def test_an_opening_broken_by_the_previous_site_is_repeated(monkeypatch, errors, opened, asked):
    calls, real = [], asyncio.sleep
    monkeypatch.setattr(site_visits.asyncio, "sleep", lambda _: real(0))

    async def goto(address, **how):
        calls.append(address)
        if len(calls) <= len(errors):
            raise RuntimeError(errors[len(calls) - 1])
        return "answer"

    async def run():
        return await site_visits.open_page(SimpleNamespace(goto=goto), "https://a.example", timeout=1)
    if opened:
        assert asyncio.run(run()) == "answer"
    else:
        with pytest.raises(RuntimeError):
            asyncio.run(run())
    assert len(calls) == asked
