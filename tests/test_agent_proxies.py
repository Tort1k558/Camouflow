"""What agents may do with proxies: look and check with `act`, change with `manage`, and never leave a profile without one."""
from types import SimpleNamespace

import pytest

from app.services import mcp_server, proxy_health
from app.services.local_api import ApiError
from app.ui.bridge import api as module
from app.ui.bridge.api import ApiBridge

SHOP = {"name": "Shop", "proxy_scheme": "http", "proxy_host": "203.0.113.5", "proxy_port": 80, "proxy_user": "anna", "proxy_password": "synthetic-secret"}


def bridge(account=SHOP, live=()):
    profiles = SimpleNamespace(_live_browsers=dict.fromkeys(live), _pending_starts={}, _parse_proxy_value=lambda value: {"proxy_host": value} if value.startswith("http") else {}, refresh=lambda: None)
    fake = SimpleNamespace(_profiles=profiles, _operations=SimpleNamespace(isReserved=lambda name: False), _account=lambda name: account, _on_main=lambda work: work())
    fake._change_proxy = lambda *args: ApiBridge._change_proxy(fake, *args)
    return fake


@pytest.mark.parametrize("tool, level, yes", [("list_proxy_groups", "read", True), ("check_proxy", "read", False), ("check_proxy", "act", True), ("change_profile", "act", False), ("change_profile", "manage", True)])
def test_levels(tool, level, yes):
    assert mcp_server.allowed(tool, level) is yes


@pytest.mark.parametrize("probe, expected", [((True, 90, "", {"country_code": "FR", "ip": "198.51.100.7"}), {"works": True, "country": "FR", "address": "198.51.100.7", "ms": 90}),
                                             ((True, 90, "", {"country_code": "DE", "ip": "198.51.100.8", "network": "hosting", "owner": "Hetzner"}), {"works": True, "country": "DE", "address": "198.51.100.8", "ms": 90, "network": "data center", "provider": "Hetzner"}),
                                             ((False, 5, "connect failed (http status 407)", {}), {"works": False, "reason": "Wrong login or password"})])
def test_the_answer_has_no_password(monkeypatch, probe, expected):
    monkeypatch.setattr(proxy_health, "probe_proxy_endpoint", lambda value, timeout_s: probe)
    answer = ApiBridge._check_proxy(bridge(), {"name": "Shop"})
    assert answer == {"name": "Shop", "proxy": "http://203.0.113.5:80", **expected} and "synthetic" not in str(answer) and "anna" not in str(answer)


def test_a_profile_without_a_proxy_is_said_so():
    answer = ApiBridge._check_proxy(bridge({"name": "Plain"}), {"name": "Plain"})
    assert answer["works"] is False and "address of this computer" in answer["reason"]


@pytest.mark.parametrize("arguments, status", [({"proxy": ""}, 400), ({"proxy_group": " "}, 400), ({"proxy": "http://x", "proxy_group": "home"}, 400), ({"proxy": "nonsense"}, 400)])
def test_what_is_refused(monkeypatch, arguments, status):
    monkeypatch.setattr(module, "profile_bulk", SimpleNamespace(set_proxy=pytest.fail, set_proxies=pytest.fail))
    with pytest.raises(ApiError) as problem:
        ApiBridge._change_profile(bridge(), {"name": "Shop", **arguments})
    assert problem.value.status == status


def test_an_open_profile_keeps_its_proxy(monkeypatch):
    monkeypatch.setattr(module, "profile_bulk", SimpleNamespace(set_proxy=pytest.fail, set_proxies=pytest.fail))
    with pytest.raises(ApiError, match="in use"):
        ApiBridge._change_profile(bridge(live=["Shop"]), {"name": "Shop", "proxy": "http://x"})
