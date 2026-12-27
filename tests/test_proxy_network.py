"""Whose address a proxy has, in the words of the services."""
import pytest

from app.services.proxy_health import network_kind


@pytest.mark.parametrize("payload, expected", [
    ({"connection": {"type": "hosting", "isp": "Hetzner Online GmbH"}}, ("hosting", "Hetzner Online GmbH")),
    ({"connection": {"type": "isp", "isp": "Orange"}}, ("isp", "Orange")),
    ({"connection": {"type": "education", "isp": "University"}}, ("", "University")),
    ({"hosting": True, "isp": "OVH"}, ("hosting", "OVH")),
    ({"hosting": False, "isp": "Orange"}, ("isp", "Orange")),
    ({"connection": "broken", "isp": 5}, ("", "")),
    ({}, ("", "")),
])
def test_kind(payload, expected):
    assert network_kind(payload) == expected
