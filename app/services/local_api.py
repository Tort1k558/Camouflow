"""HTTP interface for scripts on this computer. Transport and access checks only.

It listens on 127.0.0.1, needs the key from Settings and refuses requests sent by web pages.
What the calls do is supplied by the application as plain functions.
"""

from __future__ import annotations

import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

LOGGER = logging.getLogger(__name__)
MAX_BODY = 1024 * 1024
Handler = Callable[[Dict[str, Any]], Any]


class ApiError(Exception):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


class Reply:
    """An answer with its own status; without a body for messages that need no answer."""

    def __init__(self, status: int, body: Optional[Dict[str, Any]] = None) -> None:
        self.status, self.body = status, body


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows address reuse would let two programs share the port.
    allow_reuse_address = False


class LocalApi:
    def __init__(self, routes: Dict[Tuple[str, str], Handler], key: Callable[[], str], agent_key: Callable[[], str] = lambda: "") -> None:
        self._routes = routes
        self._key, self._agent_key = key, agent_key
        self._server: Optional[_Server] = None

    @property
    def port(self) -> int:
        return self._server.server_port if self._server else 0

    def start(self, port: int) -> None:
        self.stop()
        api = self

        class Request(BaseHTTPRequestHandler):
            timeout = 30
            server_version = "CamouFlow"
            sys_version = ""

            def do_GET(self) -> None:
                api._answer(self, "GET")

            def do_POST(self) -> None:
                api._answer(self, "POST")

            def log_message(self, *args) -> None:
                pass

        self._server = _Server(("127.0.0.1", port), Request)
        threading.Thread(target=self._server.serve_forever, daemon=True, name="local-api").start()

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()

    def _check(self, request: BaseHTTPRequestHandler) -> None:
        host = (request.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        # A page can point its own domain at this address or post here directly; scripts do neither.
        if host not in ("127.0.0.1", "localhost") or request.headers.get("Origin") is not None or request.headers.get("Sec-Fetch-Site") is not None:
            raise ApiError(403, "Requests from web pages are not accepted")
        agent_key = self._agent_key()
        scheme, _, given = (request.headers.get("Authorization") or "").partition(" ")
        key = self._key()
        sent = given.strip().encode("utf-8", "replace") if scheme.lower() == "bearer" else b""
        if agent_key and hmac.compare_digest(sent, agent_key.encode()):
            # An agent often has a command line too. Its key must not open what its access level closes.
            if urlsplit(request.path).path.rstrip("/") != "/mcp":
                raise ApiError(403, "This key is for AI agents and works only at /mcp")
            return
        if not key or not hmac.compare_digest(sent, key.encode()):
            raise ApiError(401, "Send the key from Settings in the header: Authorization: Bearer KEY")

    def _arguments(self, request: BaseHTTPRequestHandler, method: str, query: str) -> Dict[str, Any]:
        if method == "GET":
            return {name: values[-1] for name, values in parse_qs(query).items()}
        try:
            length = int(request.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Invalid Content-Length") from None
        if not 0 <= length <= MAX_BODY:
            raise ApiError(413, "The request is too large")
        try:
            body = json.loads(request.rfile.read(length) or b"{}")
        except ValueError:
            raise ApiError(400, "The request body must be JSON") from None
        if not isinstance(body, dict):
            raise ApiError(400, "The request body must be a JSON object")
        return body

    def _answer(self, request: BaseHTTPRequestHandler, method: str) -> None:
        address = urlsplit(request.path)
        try:
            self._check(request)
            handler = self._routes.get((method, address.path.rstrip("/")))
            if handler is None:
                known = any(path == address.path.rstrip("/") for _, path in self._routes)
                raise ApiError(405 if known else 404, "Wrong method for this address" if known else "Unknown address")
            status, result = 200, handler(self._arguments(request, method, address.query))
            if isinstance(result, Reply):
                status, result = result.status, result.body
        except ApiError as error:
            status, result = error.status, {"error": str(error)}
        except OSError:
            return
        except Exception as error:
            LOGGER.exception("Local API call failed")
            status, result = 500, {"error": f"Internal error: {type(error).__name__}"}
        data = b"" if status == 202 else json.dumps(result, ensure_ascii=False).encode("utf-8")
        try:
            request.send_response(status)
            request.send_header("Content-Type", "application/json; charset=utf-8")
            request.send_header("Content-Length", str(len(data)))
            request.send_header("Cache-Control", "no-store")
            request.send_header("Connection", "close")
            request.end_headers()
            request.wfile.write(data)
        except OSError:
            pass  # the caller did not wait for the answer
        request.close_connection = True
