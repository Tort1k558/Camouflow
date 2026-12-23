"""The real HTTP client against a local server; other AI tests replace the transport."""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.services.ai_agent.llm import LLMClient, LLMConfig, LLMError


@pytest.fixture
def provider():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        reply = (200, b"{}")

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, self.headers.get("Authorization"), json.loads(body)))
            status, payload = Handler.reply
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1/", Handler, seen
    server.shutdown()
    server.server_close()


def call(base, **config):
    client = LLMClient(LLMConfig(base_url=base, api_key="key", model="model", **config))
    return client, asyncio.run(client._call([{"role": "user", "content": "\u043f\u0440\u0438\u0432\u0435\u0442"}]))


def test_request_and_usage(provider):
    base, handler, seen = provider
    handler.reply = (200, json.dumps({"choices": [{"message": {"content": "ok"}}],
                                      "usage": {"prompt_tokens": 7, "completion_tokens": 2}}).encode())
    client, (status, body) = call(base)
    assert client._content(status, body) == "ok"
    assert (client.requests, client.prompt_tokens, client.completion_tokens) == (1, 7, 2)
    path, authorization, payload = seen[0]
    assert path == "/v1/chat/completions" and authorization == "Bearer key"
    assert payload["model"] == "model" and payload["messages"][0]["content"] == "\u043f\u0440\u0438\u0432\u0435\u0442"


def test_provider_errors_are_reported(provider):
    base, handler, _ = provider
    handler.reply = (429, b'{"error": "slow down"}')
    client, (status, body) = call(base)
    with pytest.raises(LLMError, match="HTTP 429"):
        client._content(status, body)
    handler.reply = (502, b"<html>bad gateway</html>")
    with pytest.raises(LLMError, match="non-JSON HTTP 502"):
        call(base)


def test_unreachable_provider(provider):
    with pytest.raises(LLMError, match="provider request failed"):
        call("http://127.0.0.1:9/v1", timeout_s=5)
