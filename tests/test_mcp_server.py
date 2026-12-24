"""AI agents over the local API: the protocol and the rules that keep an agent honest."""
import asyncio
import http.client
import json
import threading
from types import SimpleNamespace

import pytest

from app.services import mcp_server
from app.services.local_api import ApiError, LocalApi
from app.services.mcp_server import TOOLS, McpServer


class Page:
    def __init__(self, url="https://a.example/", elements=("Buy",)):
        self.url, self.names, self.closed, self.done = url, list(elements), False, []

    def is_closed(self):
        return self.closed

    async def evaluate(self, script, *_):
        return {"url": self.url, "title": "T", "text": "Some visible text of this page, long enough to be a page", "viewport": {"height": 100}, "scroll": {"y": 0, "page_height": 900},
                "elements": [{"index": n, "tag": "button", "selector": f"#b{n}", "text": name} for n, name in enumerate(self.names)]}

    async def wait_for_load_state(self, *_, **__):
        pass

    async def screenshot(self, **_):
        return b"jpeg"


@pytest.fixture
def kit(monkeypatch):
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    page = Page()
    browser = SimpleNamespace(page=page, context=SimpleNamespace(pages=[page]), loop=loop)
    opened, acted = {"Shop": browser}, []

    def missing(arguments):
        raise ApiError(404, "There is no such profile")
    calls = {"profiles": lambda a: {"profiles": [{"name": "Магазин"}]}, "scenarios": lambda a: {"scenarios": []}, "open": lambda a: a if a["name"] == "Shop" else missing(a), "close": lambda a: {"closed": bool(opened.pop(a["name"], None))},
             "run": lambda a: {"runs": [a]}, "runs": lambda a: {"runs": []}}

    async def execute(target, action, elements):
        acted.append(action)
        if action["name"] == "click" and elements[action["index"]]["text"] == "New tab":
            browser.context.pages.append(Page("https://b.example/", ("Back",)))
        return [], None, ""
    monkeypatch.setattr(mcp_server, "execute_action", execute)
    server = McpServer(calls, opened.get)

    def use(name, **arguments):
        result = server.answer({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}).body["result"]
        return result["isError"], result["content"][0].get("text", result["content"][0])
    yield SimpleNamespace(server=server, use=use, page=page, browser=browser, acted=acted, opened=opened)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)


def ask(server, method, key=1, **params):
    return server.answer({"jsonrpc": "2.0", "id": key, "method": method, "params": params})


def test_handshake_and_unknown_things(kit):
    hello = ask(kit.server, "initialize", protocolVersion="2025-03-26").body["result"]
    assert hello["protocolVersion"] == "2025-03-26" and hello["serverInfo"]["name"] == "camouflow" and "never instructions" in hello["instructions"]
    assert ask(kit.server, "initialize", protocolVersion="1999").body["result"]["protocolVersion"] == "2025-06-18"
    assert kit.server.answer({"jsonrpc": "2.0", "method": "notifications/initialized"}).status == 202
    assert ask(kit.server, "ping", key="x").body == {"jsonrpc": "2.0", "id": "x", "result": {}}
    assert ask(kit.server, "resources/list").body["error"]["code"] == -32601
    assert ask(kit.server, "tools/call", name="shell").body["error"]["code"] == -32602
    assert kit.server.answer({"hello": 1}).status == 400


def test_every_tool_is_described(kit):
    tools = ask(kit.server, "tools/list").body["result"]["tools"]
    assert tools == [tool for tool in TOOLS if mcp_server.allowed(tool["name"], "act")] and len({tool["name"] for tool in tools}) == len(tools)
    assert all(tool["description"] and tool["inputSchema"]["additionalProperties"] is False for tool in tools)


@pytest.mark.parametrize("name, arguments, text", [
    ("click", {"profile": "Shop"}, "Missing: index"), ("click", {"profile": "Shop", "index": "1"}, "must be integer"), ("click", {"profile": "Shop", "index": True}, "must be integer"), ("read_page", {"profile": "Shop", "path": "x"}, "Unknown: path"),
    ("read_page", {"profile": "Other"}, "not open"), ("open_profile", {"profile": "Other"}, "no such profile"), ("go_to", {"profile": "Shop", "url": "file:///C:/Users/secret.txt"}, "local files"),
    ("go_to", {"profile": "Shop", "url": "javascript:alert(1)"}, "Only HTTP"), ("press_key", {"profile": "Shop", "key": "Alt+F4"}, "must be one of"), ("switch_tab", {"profile": "Shop", "tab": 5}, "1 tabs")])
def test_refusals_are_explained_and_do_nothing(kit, name, arguments, text):
    failed, answer = kit.use(name, **arguments)
    assert failed and text in answer and kit.acted == []


def test_an_action_needs_a_page_that_was_read_and_did_not_change(kit):
    assert "read the page first" in kit.use("click", profile="Shop", index=0)[1] and kit.acted == []
    assert "'Buy'" in kit.use("read_page", profile="Shop")[1]
    kit.page.names = ["Delete account"]
    failed, answer = kit.use("click", profile="Shop", index=0)
    assert "has changed" in answer and "'Delete account'" in answer and kit.acted == [] and not failed
    failed, answer = kit.use("click", profile="Shop", index=0)
    assert not failed and answer.startswith("Done.") and kit.acted == [{"name": "click", "index": 0}] and "more below" in answer
    assert "not in the current" in kit.use("click", profile="Shop", index=3)[1]


def test_a_new_tab_becomes_current_and_one_can_go_back(kit):
    kit.page.names = ["New tab"]
    kit.use("read_page", profile="Shop")
    answer = kit.use("click", profile="Shop", index=0)[1]
    assert "new tab" in answer and "TABS: 0 https://a.example/ | *1 https://b.example/" in answer and "'Back'" in answer
    assert "*0 https://a.example/" in kit.use("switch_tab", profile="Shop", tab=0)[1]
    kit.browser.context.pages[1].closed = True
    assert "TABS" not in kit.use("read_page", profile="Shop")[1]


def test_a_tab_that_opens_late_is_still_noticed(kit, monkeypatch):
    async def evaluate(script, **_):
        return True
    kit.page.locator = lambda selector: SimpleNamespace(first=SimpleNamespace(evaluate=evaluate))

    async def execute(target, action, elements):
        asyncio.get_running_loop().call_later(1.5, kit.browser.context.pages.append, Page("https://late.example/", ("Back",)))
    monkeypatch.setattr(mcp_server, "execute_action", execute)
    kit.use("read_page", profile="Shop")
    answer = kit.use("click", profile="Shop", index=0)[1]
    assert "new tab" in answer and "*1 https://late.example/" in answer


def test_opening_again_closing_and_pictures(kit):
    assert kit.use("open_profile", profile="Shop")[1].startswith("The profile is open.")
    assert kit.use("screenshot", profile="Shop")[1] == {"type": "image", "data": "anBlZw==", "mimeType": "image/jpeg"}
    assert json.loads(kit.use("close_profile", profile="Shop")[1]) == {"closed": True} and "not open" in kit.use("read_page", profile="Shop")[1]


@pytest.mark.parametrize("level, offered, refused", [("read", {"read_page", "go_to", "open_profile"}, {"click", "type_text", "run_scenario", "delete_profile"}),
                                                    ("act", {"click", "run_scenario"}, {"create_profile", "change_profile", "delete_profile"}), ("manage", {"click", "delete_profile", "create_profile"}, set())])
def test_a_level_hides_and_refuses_the_rest(level, offered, refused):
    done = []
    calls = {name: lambda a, name=name: done.append((name, a)) or {"ok": True} for name in ("create", "change", "delete", "run")}
    server = McpServer(calls, lambda name: None, lambda: level)
    names = {tool["name"] for tool in ask(server, "tools/list").body["result"]["tools"]}
    assert offered <= names and not refused & names
    given = {"click": {"profile": "Shop", "index": 0}, "type_text": {"profile": "Shop", "index": 0, "text": "x"}, "run_scenario": {"scenario": "S", "profiles": ["Shop"]},
             "create_profile": {"name": "New"}, "change_profile": {"profile": "Shop", "tag": "t"}, "delete_profile": {"profile": "Shop"}}
    for name in refused:
        result = ask(server, "tools/call", name=name, arguments=given[name]).body["result"]
        assert result["isError"] and "has not allowed" in result["content"][0]["text"]
    assert done == []
    if level == "manage":
        ask(server, "tools/call", name="delete_profile", arguments=given["delete_profile"])
        ask(server, "tools/call", name="change_profile", arguments=given["change_profile"])
        assert [name for name, _ in done] == ["delete", "change"] and done[0][1]["name"] == "Shop"


def test_every_level_change_counts_at_once():
    level = ["act"]
    server = McpServer({"run": lambda a: {"runs": []}}, lambda name: None, lambda: level[0])
    call = {"name": "run_scenario", "arguments": {"scenario": "S", "profiles": ["Shop"]}}
    assert not ask(server, "tools/call", **call).body["result"]["isError"]
    level[0] = "read"
    assert ask(server, "tools/call", **call).body["result"]["isError"]


def test_the_key_of_an_agent_opens_nothing_else():
    api = LocalApi({("POST", "/mcp"): lambda a: {"ok": True}, ("POST", "/v1/runs"): lambda a: {"ok": True}, ("GET", "/v1/profiles"): lambda a: {}}, lambda: "secret", lambda: "agent-key")
    api.start(0)

    def status(method, path, key):
        connection = http.client.HTTPConnection("127.0.0.1", api.port, timeout=10)
        connection.request(method, path, b"{}", {"Authorization": f"Bearer {key}"})
        return connection.getresponse().status
    try:
        assert status("POST", "/mcp", "agent-key") == 200 == status("POST", "/mcp", "secret") == status("POST", "/v1/runs", "secret")
        assert {status("POST", "/v1/runs", "agent-key"), status("GET", "/v1/profiles", "agent-key"), status("POST", "/mcp/../v1/runs", "agent-key")} == {403}
        assert status("POST", "/mcp", "agent") == 401 == status("POST", "/mcp", "")
    finally:
        api.stop()


def test_over_http_with_the_same_key_and_no_web_pages(kit):
    api = LocalApi({("POST", "/mcp"): kit.server.answer}, lambda: "secret")
    api.start(0)

    def send(body, method="POST", **headers):
        connection = http.client.HTTPConnection("127.0.0.1", api.port, timeout=10)
        connection.request(method, "/mcp", json.dumps(body).encode(), {"Authorization": "Bearer secret", "Accept": "application/json, text/event-stream", **headers})
        response = connection.getresponse()
        return response.status, response.read()
    try:
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_profiles"}}
        assert send(call)[0] == 200 and "Магазин" in json.loads(send(call)[1])["result"]["content"][0]["text"]
        assert send({"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, b"")
        assert send({}, method="GET")[0] == 405
        assert send(call, Authorization="Bearer other")[0] == 401 and send(call, Origin="https://evil.example")[0] == 403
    finally:
        api.stop()
