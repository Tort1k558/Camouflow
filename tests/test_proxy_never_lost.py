"""A proxy that was given to a profile is used, or the profile does not open. It never opens directly."""
from types import SimpleNamespace

import pytest

from app.core.proxy_utils import parse_proxy
from app.services.proxy_policy import account_proxy
from app.ui.bridge import profiles as module
from app.ui.bridge.profiles import ProfilesBridge

FORMS = ["socks5://10.0.0.1:1080:anna:pass", "http://10.0.0.1:8080:anna:pass", "10.0.0.1:1080:anna:pass", "socks5://anna:pass@10.0.0.1:1080", "anna:pass@10.0.0.1:1080", "socks5://10.0.0.1:1080", "10.0.0.1:1080",
         "http://proxy.test:8080:user-country-de:pass", "socks5://[2001:db8::1]:1080:anna:pass", "[2001:db8::1]:1080:anna:pass", "SOCKS5://10.0.0.1:1080:anna:pass", "socks5://10.0.0.1:1080:anna:p:a:s"]


@pytest.mark.parametrize("value", FORMS)
def test_the_check_and_the_opening_understand_the_same(value):
    """parse_proxy is what the check uses; a proxy that passed it must be the one that opens."""
    opened = parse_proxy(account_proxy(ProfilesBridge._parse_proxy_value(value)))[1]
    assert opened is not None and opened.host.strip("[]") in value and str(opened.port) in value
    if "anna" in value:
        assert opened.username == "anna" and opened.password == ("p:a:s" if value.endswith("p:a:s") else "pass")
    if "://" in value:
        checked = parse_proxy(value)[1]
        assert checked is None or (checked.host, int(checked.port), checked.scheme) == (opened.host, int(opened.port), opened.scheme)


def accounts(monkeypatch, proxies, proxy_id="p1"):
    monkeypatch.setattr(module, "cloud_profile_scope", lambda *_: "scope")
    client = SimpleNamespace(proxies=lambda: proxies, profiles=lambda: [{"id": "1", "name": "Shop", "proxy_id": proxy_id, "settings": {}}], session=SimpleNamespace(url="", team_id=""))
    bridge = SimpleNamespace(_parse_proxy_value=ProfilesBridge._parse_proxy_value)
    return ProfilesBridge._server_accounts(bridge, client)[0]


@pytest.mark.parametrize("value", FORMS)
def test_a_team_profile_gets_its_proxy(monkeypatch, value):
    assert "10.0.0.1" in account_proxy(accounts(monkeypatch, [{"id": "p1", "value": value}])) or "proxy.test" in value or "2001:db8" in value


@pytest.mark.parametrize("proxies", [[], [{"id": "p1", "value": "something else"}], [{"id": "p1", "value": ""}], [{"id": "p2", "value": FORMS[0]}]])
def test_an_unknown_proxy_does_not_mean_no_proxy(monkeypatch, proxies):
    assert account_proxy(accounts(monkeypatch, proxies)) == f"socks5://{module.UNREADABLE_PROXY}:1"


def test_a_profile_without_a_proxy_has_none(monkeypatch):
    assert account_proxy(accounts(monkeypatch, [], proxy_id=None)) == ""


@pytest.mark.parametrize("value", FORMS)
def test_scenarios_of_a_team_read_the_proxy_in_the_same_way(value):
    from app.services.cloud_sync import CloudWorkspaceSync
    row = {"name": "Shop", "browser_engine": "native", "settings": {"locale": "de-DE", "variables": {"a": "1"}}}
    account = CloudWorkspaceSync._profile_from_remote(row, value)
    assert account_proxy(account) == account_proxy(ProfilesBridge._parse_proxy_value(value)) != ""
    assert account["native_settings"] == {"locale": "de-DE"} and account["extra_fields"] == {"a": "1"}


def test_only_one_place_reads_proxies():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "app"
    assert "urlsplit" not in (root / "ui/bridge/profiles.py").read_text(encoding="utf-8-sig") and "proxy_fields" in (root / "services/cloud_sync.py").read_text(encoding="utf-8-sig")
    source = (root / "ui/bridge/operations.py").read_text(encoding="utf-8-sig")
    assert source.index("_profile_from_remote(row") < source.index("is not recognized, so the browser was not opened") < source.index('client.lock_profile(row["id"])')
