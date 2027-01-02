"""The overview says why a proxy does not work in the same words as the page of proxies."""
import pytest

from app.ui.bridge.dashboard import DashboardBridge
from app.ui.bridge.proxies import ProxiesBridge


@pytest.mark.parametrize("error", ["Proxy authentication failed", "HTTP 407", "timed out", "[Errno 11001] getaddrinfo failed", "something new", ""])
def test_one_reason_everywhere(error):
    check = {"status": "fail", "error": error}
    bridge = type("Bridge", (), {"_shared": []})()
    rows = DashboardBridge._issue_rows(bridge, [], {"Default": {"proxies": [{"value": "192.0.2.2:8000:u:p", "last_check": check}]}}, [])
    assert [row["desc"] for row in rows] == [ProxiesBridge._failure_reason(check) or "Proxy check failed"] and "u:p" not in rows[0]["title"]
