import http.client
import json
import logging
from types import SimpleNamespace

import pytest

from app.core.browser_interface import BrowserInterface
from app.services.local_api import MAX_BODY, ApiError, LocalApi


@pytest.fixture
def api():
    def fail(arguments):
        raise ApiError(409, "busy")

    server = LocalApi({("GET", "/v1/echo"): lambda arguments: arguments, ("POST", "/v1/echo"): lambda arguments: arguments,
                       ("POST", "/v1/fail"): fail, ("POST", "/v1/crash"): lambda arguments: 1 / 0}, lambda: "secret")
    server.start(0)
    yield server
    server.stop()


def call(api, method="GET", path="/v1/echo", body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", api.port, timeout=10)
    values = {"Authorization": "Bearer secret", **{name.replace("_", "-"): value for name, value in headers.items()}}
    connection.request(method, path, body, {name: value for name, value in values.items() if value is not None})
    response = connection.getresponse()
    result = response.status, json.loads(response.read())
    connection.close()
    return result


def test_calls_receive_arguments(api):
    assert call(api, path="/v1/echo?id=5") == (200, {"id": "5"})
    assert call(api, "POST", body=json.dumps({"name": "Магазин"}).encode()) == (200, {"name": "Магазин"})
    assert call(api, "POST") == (200, {})


@pytest.mark.parametrize("header", [None, "", "secret", "Bearer", "Bearer wrong", "Bearer s\u00e9cret", "Basic secret"])
def test_key_is_required(api, header):
    assert call(api, Authorization=header)[0] == 401


def test_nothing_is_accepted_without_a_configured_key():
    server = LocalApi({("GET", "/v1/echo"): lambda arguments: arguments}, lambda: "")
    server.start(0)
    try:
        assert call(server, Authorization="Bearer ")[0] == 401
    finally:
        server.stop()


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Origin": "null"}, {"Host": "evil.example:36120"}, {"Sec_Fetch_Site": "cross-site"}])
def test_web_pages_are_refused_even_with_the_key(api, headers):
    assert call(api, **headers)[0] == 403


@pytest.mark.parametrize("method,path,body,status", [
    ("GET", "/v1/unknown", None, 404), ("GET", "/v1/fail", None, 405), ("POST", "/v1/echo", b"{", 400), ("POST", "/v1/echo", b"[]", 400),
    ("POST", "/v1/fail", b"{}", 409), ("POST", "/v1/crash", b"{}", 500),
])
def test_problems_are_explained(api, method, path, body, status):
    code, answer = call(api, method, path, body)
    assert code == status and answer["error"] and "division" not in answer["error"]


def test_large_request_is_refused_before_reading(api):
    assert call(api, "POST", Content_Length=str(MAX_BODY + 1))[0] == 413


def test_busy_port_is_reported_and_stop_frees_it(api):
    other = LocalApi({}, lambda: "secret")
    with pytest.raises(OSError):
        other.start(api.port)
    port = api.port
    api.stop()
    other.start(port)
    other.stop()


def browser(tmp_path, engine, allowed):
    return SimpleNamespace(allow_automation=allowed, user_data_dir=tmp_path, browser_engine=engine, profile_name="A", logger=logging.getLogger("test"))


def test_automation_address(tmp_path):
    marker = tmp_path / "DevToolsActivePort"
    marker.write_text("1\n/old", encoding="ascii")
    closed, opened = browser(tmp_path, "native", False), browser(tmp_path, "native", True)
    assert BrowserInterface._automation_arguments(closed) == [] and marker.exists()
    assert BrowserInterface._automation_arguments(opened) == ["--remote-debugging-port=0"] and not marker.exists()
    assert BrowserInterface._read_automation_url(opened) == ""
    marker.write_text("5123\n/devtools/browser/x\n", encoding="ascii")
    assert BrowserInterface._read_automation_url(opened) == "ws://127.0.0.1:5123/devtools/browser/x"
    assert BrowserInterface._read_automation_url(closed) == ""
    assert BrowserInterface._read_automation_url(browser(tmp_path, "camoufox", True)) == ""


def test_the_first_time_gets_a_port_of_its_own_and_later_nothing_changes(monkeypatch):
    from app.ui.bridge import api as subject

    settings = {}
    monkeypatch.setattr(subject, "db_get_setting", settings.get)
    monkeypatch.setattr(subject, "db_set_settings", settings.update)
    started = []
    bridge = SimpleNamespace(_start=lambda: started.append(settings.get("local_api_port")), _api=SimpleNamespace(stop=lambda: None), _error="", changed=SimpleNamespace(emit=lambda: None))
    subject.ApiBridge.setEnabled(bridge, True)
    port = settings["local_api_port"]
    assert 20000 <= int(port) < 49000 and int(port) != subject.DEFAULT_PORT and started == [port]
    subject.ApiBridge.setEnabled(bridge, False)
    subject.ApiBridge.setEnabled(bridge, True)
    assert settings["local_api_port"] == port
    assert len({subject._own_port() for _ in range(5)}) > 1

    settings.clear()
    settings["local_api_key"] = "in use since an earlier version"
    subject.ApiBridge.setEnabled(bridge, True)
    assert "local_api_port" not in settings
