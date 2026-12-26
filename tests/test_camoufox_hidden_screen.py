"""A profile has the same screen with a window and without one, and nothing is waited for without a reason."""
import socket
from pathlib import Path

import pytest

from app.core import camoufox_options


@pytest.mark.parametrize("hidden", [True, False])
def test_the_wrapper_prepares_both_modes_alike(monkeypatch, hidden):
    import camoufox.utils
    seen = []
    monkeypatch.setattr(camoufox.utils, "launch_options", lambda **given: (seen.append(given["headless"]), {"env": {"CAMOU_CONFIG_1": "{}"}, "headless": given["headless"]})[1])
    options = camoufox_options.finalize({"headless": hidden, "persistent_context": True})["from_options"]
    assert seen == [False] and options["headless"] is hidden


def test_the_bridge_to_a_proxy_answers_at_once():
    from app.core.proxy_utils import LocalSocksProxyServer, parse_proxy
    bridge = LocalSocksProxyServer(parse_proxy("socks5://127.0.0.1:9")[1])
    bridge.start()
    try:
        with socket.create_connection(("127.0.0.1", bridge.port), 1) as client:
            client.sendall(b"\x05\x01\x00")
            assert client.recv(2) == b"\x05\x00"
    finally:
        bridge.stop()
    source = (Path(__file__).resolve().parents[1] / "app/core/browser_launchers.py").read_text(encoding="utf-8-sig")
    assert "sleep(" not in source
