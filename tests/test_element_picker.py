"""Show on the page: which inputs offer it, which address opens, and what becomes of the browser."""
import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services import element_picker
from app.services.task_inputs import element_inputs, first_address
from app.ui.bridge.picker import PickerBridge

STEPS = [{"action": "start"}, {"action": "goto", "url": "{{page_url}}"}, {"action": "extract_text", "selector": "{{price}} >> nth=0"}, {"action": "click", "selector": "#buy"}]


def test_which_inputs_are_elements_and_which_page_opens():
    assert element_inputs(STEPS) == {"price"}
    assert first_address(STEPS, {"page_url": " https://shop.test/a "}) == "https://shop.test/a"
    assert first_address(STEPS, {"page_url": ""}) == "" and first_address(STEPS[:1], {}) == ""


def bridge(live=(), pending=()):
    profiles = SimpleNamespace(_live_browsers=dict(live), _pending_starts=dict.fromkeys(pending), _start_waiting=[], startProfile=Mock(), stopProfile=Mock())
    made = PickerBridge(SimpleNamespace(notify=Mock()), profiles)
    made._timer = Mock()
    return made


def test_without_an_address_nothing_opens():
    made = bridge()
    made.start("price", "Shop", "", {})
    made._profiles.startProfile.assert_not_called()
    made._state.notify.assert_called_once_with("Enter the address of the page first")
    assert made.busyWith == ""


def test_a_profile_that_was_refused_ends_the_choice():
    made = bridge()
    made.start("price", "Shop", "shop.test", {"hint": "h"})
    assert made.busyWith == "price" and made._job["address"].startswith("http")
    made._opened()
    assert made.busyWith == "" and not made._profiles.stopProfile.called


def test_only_a_browser_opened_for_this_is_closed():
    for live, closed in ((False, True), (True, False)):
        browser = SimpleNamespace(ready=True)
        made, got = bridge({"Shop": browser} if live else {}), []
        made.picked.connect(lambda *found: got.append(found))
        made.start("price", "Shop", "shop.test", {})
        made._profiles._live_browsers["Shop"] = browser
        made._done({"selector": ".price", "text": "34"})
        assert got == [("price", ".price", "34")] and made._profiles.stopProfile.called is closed


@pytest.mark.parametrize("ends, result", [("closed", "error"), ("answer", {"selector": "a", "text": ""})])
def test_the_choice_goes_on_after_the_page_has_changed(monkeypatch, ends, result):
    asked = []

    async def evaluate(script, words):
        asked.append(1)
        if len(asked) < 3 or ends == "closed":
            raise RuntimeError("Execution context was destroyed")
        return result

    async def ready(*args, **kwargs):
        return None
    page = SimpleNamespace(evaluate=evaluate, wait_for_load_state=ready, is_closed=lambda: ends == "closed" and len(asked) >= 2)
    if ends == "closed":
        with pytest.raises(RuntimeError, match="closed before"):
            asyncio.run(element_picker.pick(page, {}))
    else:
        assert asyncio.run(element_picker.pick(page, {})) == result


def test_the_editor_offers_the_last_address_before_the_step():
    from app.ui.bridge.scenarios import ScenariosBridge

    steps = [{"action": "start"}, {"action": "goto", "url": "https://a.test"}, {"action": "new_tab", "value": "https://b.test"}, {"action": "goto", "url": "{{page}}"}, {"action": "click"}]
    found = [ScenariosBridge.stepAddress(SimpleNamespace(_current_steps=steps, _selected_step_index=index)) for index in (-1, 1, 2, 4)]
    assert found == ["", "", "https://a.test", "https://b.test"]
