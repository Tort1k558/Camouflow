"""An open profile shows the address that sites see, learned through its own proxy."""
from types import SimpleNamespace

import pytest

from app.core.browser_proxy_service import BrowserProxyService
from app.ui.bridge.profiles import ProfilesBridge, exit_of

DETAILS = SimpleNamespace(host="10.0.0.1", port=1080)


@pytest.mark.parametrize("details, place, expected", [
    (DETAILS, {"country_code": "PL", "ip": "203.0.113.2"}, "PL · 203.0.113.2"), (DETAILS, {"country_code": "PL", "query": "203.0.113.2"}, "PL · 203.0.113.2"),
    (DETAILS, {"country_code": "PL"}, "PL"), (DETAILS, None, ""), (None, {"country_code": "PL", "ip": "203.0.113.2"}, "")])
def test_the_address_from_the_start(details, place, expected):
    service = SimpleNamespace(proxy_details=details, _place=(0, place) if place else None)
    service.address_seen = lambda: BrowserProxyService.address_seen(service)
    assert BrowserProxyService.exit_seen(service) == expected
    assert not details or service.address_seen() == expected


def test_a_changed_address_replaces_it_only_for_the_same_proxy():
    def browser(seen):
        return SimpleNamespace(_proxy_service=SimpleNamespace(exit_seen=lambda: seen))
    bridge = SimpleNamespace(_live_browsers={"A": browser("PL · 1.1.1.1"), "B": browser("DE · 2.2.2.2")}, _proxy_for=lambda account: account["proxy"],
                             _cached_account=lambda name: {"proxy": name}, _render_accounts=lambda: None)
    ProfilesBridge.exit_changed(bridge, lambda proxy: proxy == "A", "PL · 3.3.3.3")
    assert [exit_of(bridge._live_browsers.get(name)) for name in ("A", "B", "closed")] == ["PL · 3.3.3.3", "DE · 2.2.2.2", ""]
