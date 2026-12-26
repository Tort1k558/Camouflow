"""A new IP is reported only when the proxy really comes out somewhere else."""
from types import SimpleNamespace

import httpx
import pytest

from app.services import ip_change

PROXY, LINK = "socks5://10.0.0.1:1080:anna:pass", "https://provider.test/change?key=SECRET"


@pytest.fixture(autouse=True)
def storage(monkeypatch):
    values = {}
    monkeypatch.setattr(ip_change, "db_get_setting", values.get)
    monkeypatch.setattr(ip_change, "db_set_setting", values.__setitem__)
    return values


def test_one_proxy_has_one_link_however_it_is_written():
    ip_change.save_link(PROXY, LINK)
    for same in ("10.0.0.1:1080:anna:pass", "socks5://anna:pass@10.0.0.1:1080"):
        assert ip_change.link_for(same) == LINK
    for other in ("10.0.0.1:1080:boris:pass", "10.0.0.1:1081:anna:pass", "", "nonsense"):
        assert ip_change.link_for(other) == ""


def test_editing_moves_and_an_empty_link_removes(storage):
    ip_change.save_link(PROXY, LINK)
    ip_change.save_link("10.0.0.2:1080:anna:pass", LINK, before=PROXY)
    assert ip_change.link_for(PROXY) == "" and ip_change.link_for("10.0.0.2:1080:anna:pass") == LINK
    ip_change.save_link("10.0.0.2:1080:anna:pass", "")
    assert storage[ip_change.SETTING] == "{}"


@pytest.mark.parametrize("link", ["file:///c:/x", "javascript:alert(1)", "provider.test/x", "https://", "https://a b"])
def test_other_addresses_are_refused(link):
    with pytest.raises(ValueError, match="http"):
        ip_change.save_link(PROXY, link)


@pytest.mark.parametrize("line, expected", [("h:1:u:p[https://x.test/c?k=1]", ("h:1:u:p", "https://x.test/c?k=1")), ("h:1:u:p https://x.test/c", ("h:1:u:p", "https://x.test/c")),
                                            ("http://u:p@h:1", ("http://u:p@h:1", "")), (" h:1:u:p ", ("h:1:u:p", "")), ("[2001:db8::1]:1080", ("[2001:db8::1]:1080", ""))])
def test_links_in_a_list(line, expected):
    assert ip_change.split_line(line) == expected


def run(monkeypatch, addresses, answer=200, error=None):
    """addresses: what every look at the proxy finds; None is a proxy that does not answer."""
    ip_change.save_link(PROXY, LINK)
    asked, left = [], list(addresses)

    def look(*_, **__):
        found = left.pop(0) if len(left) > 1 else left[0]
        return (bool(found), 1, "", {"ip": found, "country": "Poland"} if found else {})

    def get(link, **_):
        asked.append(link)
        if error:
            raise error
        return SimpleNamespace(is_error=answer >= 400, status_code=answer)
    monkeypatch.setattr(ip_change, "probe_proxy_endpoint", look)
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(ip_change, "WAIT_SECONDS", 0.05)
    try:
        return ip_change.change(PROXY, pause=lambda _: __import__("time").sleep(0.01))
    finally:
        assert asked == [LINK]


def test_it_waits_for_the_new_address(monkeypatch):
    assert run(monkeypatch, ["1.1.1.1", "1.1.1.1", None, "2.2.2.2"])["ip"] == "2.2.2.2"
    assert run(monkeypatch, [None, "2.2.2.2"])["ip"] == "2.2.2.2"  # it did not work before


@pytest.mark.parametrize("addresses, options, reason", [(["1.1.1.1"], {}, "still 1.1.1.1"), (["1.1.1.1", None], {}, "not come back"), (["1.1.1.1"], {"answer": 429}, "refused.*429"),
                                                        (["1.1.1.1"], {"error": httpx.ConnectError("cannot reach " + LINK)}, "did not open: ConnectError$")])
def test_failures_have_a_reason_and_never_show_the_link(monkeypatch, addresses, options, reason):
    with pytest.raises(RuntimeError, match=reason) as caught:
        run(monkeypatch, addresses, **options)
    assert "SECRET" not in str(caught.value)


def test_a_proxy_without_a_link():
    with pytest.raises(RuntimeError, match="no link"):
        ip_change.change(PROXY)


def test_a_long_list_asks_the_store_once(monkeypatch, storage):
    from app.ui.bridge.ip_change import IpChangeBridge
    ip_change.save_link(PROXY, LINK)
    bridge, asked, real = IpChangeBridge(SimpleNamespace(), SimpleNamespace(), None), [], ip_change.link_for
    monkeypatch.setattr(ip_change, "link_for", lambda proxy: asked.append(proxy) or real(proxy))
    assert [bridge.linkFor(PROXY) for _ in range(5)] == [LINK] * 5 and asked == [PROXY]
    assert bridge.saveLink(PROXY, PROXY, "") and bridge.linkFor(PROXY) == ""  # a change is seen at once


def test_rows_take_the_proxy_from_the_loaded_list():
    from app.ui.bridge.ip_change import IpChangeBridge
    loaded = SimpleNamespace(_pools_cache={"Home": {"proxies": [{"value": PROXY}, "old text", {}]}, "Odd": None})
    bridge = IpChangeBridge(SimpleNamespace(), SimpleNamespace(), loaded)
    assert [bridge.shownProxy("Home", n) for n in (0, 1, 2, 3, -1)] == [PROXY, "", "", "", ""] and bridge.shownProxy("Odd", 0) == bridge.shownProxy("None", 0) == ""
