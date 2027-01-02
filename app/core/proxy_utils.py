import logging
import select
import socket
import socketserver
import threading
from dataclasses import dataclass
from typing import Dict, Optional, Tuple
from urllib.parse import unquote, urlparse, urlsplit

import socks


LOGGER = logging.getLogger("proxy_log")
LOGGER.propagate = True


@dataclass
class ProxyDetails:
    scheme: str
    host: str
    port: int
    username: Optional[str]
    password: Optional[str]


class _ProxyTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, handler_cls, proxy_details: ProxyDetails):
        self.proxy_details = proxy_details
        self.logger = logging.getLogger("proxy_log")
        self.stopping = threading.Event()
        self._connections = set()
        self._connections_lock = threading.Lock()
        super().__init__(address, handler_cls)

    def process_request(self, request, client_address):
        with self._connections_lock:
            stopping = self.stopping.is_set()
            if not stopping:
                self._connections.add(request)
        if stopping:
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def close_request(self, request):
        with self._connections_lock:
            self._connections.discard(request)
        super().close_request(request)

    def stop_connections(self):
        self.stopping.set()
        with self._connections_lock:
            connections = list(self._connections)
        for connection in connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            connection.close()


class SocksBridgeHandler(socketserver.StreamRequestHandler):
    """
    Minimal SOCKS5 server that forwards via an upstream SOCKS4/5 proxy.
    Local side: no authentication.
    """

    timeout = 10

    def handle(self):
        try:
            if not self._handshake():
                return
            cmd, _, target_host, target_port = self._read_request()
            if cmd != 0x01:
                self._send_reply(0x07)  # Command not supported
                return
            upstream = self._open_socks_connection(target_host, target_port)
            if not upstream:
                self._send_reply(0x01)  # General failure
                return

            bound_addr, bound_port = upstream.getsockname()[:2]
            self._send_reply(0x00, bound_addr, bound_port)
            self._pipe(upstream)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            return
        except OSError:
            return
        except Exception:
            return

    def _recv_exact(self, size: int) -> Optional[bytes]:
        buf = b""
        while len(buf) < size:
            chunk = self.connection.recv(size - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf

    def _handshake(self) -> bool:
        header = self._recv_exact(2)
        if not header:
            return False
        ver, nmethods = header[0], header[1]
        if ver != 5:
            return False
        methods = self._recv_exact(nmethods)
        if methods is None:
            return False
        if not methods or 0x00 not in methods:
            self.connection.sendall(b"\x05\xff")
            return False
        # Respond with "no authentication"
        try:
            self.connection.sendall(b"\x05\x00")
        except Exception:
            return False
        return True

    def _read_request(self):
        header = self._recv_exact(4)
        if not header:
            raise ConnectionError("SOCKS request header missing")
        ver, cmd, _, atyp = header
        if ver != 5:
            raise ConnectionError("Unsupported SOCKS version")

        if atyp == 0x01:  # IPv4
            raw_addr = self._recv_exact(4)
            host = socket.inet_ntoa(raw_addr)
        elif atyp == 0x03:  # Domain
            length_raw = self._recv_exact(1)
            if not length_raw:
                raise ConnectionError("Domain length missing")
            length = length_raw[0]
            raw_addr = self._recv_exact(length)
            host = raw_addr.decode("idna")
        elif atyp == 0x04:  # IPv6
            raw_addr = self._recv_exact(16)
            host = socket.inet_ntop(socket.AF_INET6, raw_addr)
        else:
            raise ConnectionError("Unsupported address type")
        raw_port = self._recv_exact(2)
        if not raw_port:
            raise ConnectionError("Port missing")
        port = int.from_bytes(raw_port, "big")
        return cmd, atyp, host, port

    def _send_reply(self, rep: int, bound_host: str = "0.0.0.0", bound_port: int = 0):
        try:
            try:
                addr_bytes = socket.inet_aton(bound_host)
                atyp = 0x01
            except OSError:
                try:
                    addr_bytes = socket.inet_pton(socket.AF_INET6, bound_host)
                    atyp = 0x04
                except OSError:
                    host_bytes = bound_host.encode("idna")
                    addr_bytes = bytes([len(host_bytes)]) + host_bytes
                    atyp = 0x03
            reply = b"\x05" + bytes([rep, 0x00, atyp]) + addr_bytes + bound_port.to_bytes(2, "big")
            self.connection.sendall(reply)
        except Exception:
            pass

    def _open_socks_connection(self, host: str, port: int) -> Optional[socket.socket]:
        details: ProxyDetails = self.server.proxy_details
        scheme = details.scheme.lower()
        proxy_type = socks.SOCKS5 if "5" in scheme else socks.SOCKS4
        try:
            return socks.create_connection(
                (host, port), timeout=10, proxy_type=proxy_type,
                proxy_addr=details.host, proxy_port=details.port, proxy_rdns=True,
                proxy_username=details.username, proxy_password=details.password,
            )
        except OSError:
            return None

    def _pipe(self, upstream: socket.socket):
        client = self.connection
        peers = {client: upstream, upstream: client}
        pending = {client: bytearray(), upstream: bytearray()}
        reading = {client, upstream}
        write_closed = set()
        buffer_limit = 64 * 1024
        stopping = getattr(getattr(self, "server", None), "stopping", None)
        try:
            client.setblocking(False)
            upstream.setblocking(False)
            while (reading or any(pending.values())) and (stopping is None or not stopping.is_set()):
                for connection, peer in peers.items():
                    if peer not in reading and not pending[connection] and connection not in write_closed:
                        connection.shutdown(socket.SHUT_WR)
                        write_closed.add(connection)
                readable, writable, _ = select.select(
                    [connection for connection in reading if len(pending[peers[connection]]) < buffer_limit],
                    [connection for connection in peers if pending[connection]],
                    [], 60,
                )
                for connection in writable:
                    try:
                        sent = connection.send(pending[connection])
                    except BlockingIOError:
                        continue
                    if not sent:
                        return
                    del pending[connection][:sent]
                for connection in readable:
                    peer = peers[connection]
                    try:
                        data = connection.recv(min(8192, buffer_limit - len(pending[peer])))
                    except BlockingIOError:
                        continue
                    if data:
                        pending[peer].extend(data)
                    else:
                        reading.remove(connection)
            for connection in peers:
                if connection not in write_closed:
                    connection.shutdown(socket.SHUT_WR)
        except OSError:
            return
        finally:
            upstream.close()


class HttpSocksBridgeHandler(SocksBridgeHandler):
    """Expose an HTTP proxy while retaining the selected SOCKS upstream."""

    rbufsize = 0

    def _http_error(self, status: int) -> None:
        self.connection.sendall(
            f"HTTP/1.1 {status} Proxy Error\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii")
        )

    def handle(self):
        upstream = None
        try:
            request = self.rfile.readline(8193)
            if len(request) > 8192 or not request.endswith(b"\r\n"):
                self._http_error(400)
                return
            method, target, version = request[:-2].decode("ascii").split(" ")
            if version not in {"HTTP/1.0", "HTTP/1.1"} or not method.isalpha():
                self._http_error(400)
                return
            headers = []
            upgrading = False
            size = len(request)
            while True:
                line = self.rfile.readline(32769 - size)
                size += len(line)
                if size > 32768 or not line.endswith(b"\r\n"):
                    self._http_error(400)
                    return
                if line == b"\r\n":
                    break
                key, separator, _ = line.partition(b":")
                if not separator or not key or any(character <= 32 or character >= 127 for character in key):
                    self._http_error(400)
                    return
                if key.lower() == b"upgrade":
                    upgrading = True
                if key.lower() not in {b"proxy-authorization", b"proxy-connection", b"host", b"connection"}:
                    headers.append(line)
            connect = method == "CONNECT"
            parsed = urlsplit("//" + target if connect else target)
            if not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.fragment:
                self._http_error(400)
                return
            if connect:
                if parsed.path or parsed.query or parsed.port is None:
                    self._http_error(400)
                    return
                port = parsed.port
            else:
                if parsed.scheme != "http":
                    self._http_error(400)
                    return
                port = parsed.port if parsed.port is not None else 80
            if not 1 <= port <= 65535:
                self._http_error(400)
                return
            upstream = self._open_socks_connection(parsed.hostname, port)
            if upstream is None:
                self._http_error(502)
                return
            if connect:
                self.connection.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            else:
                path = parsed.path or "/"
                if parsed.query:
                    path += "?" + parsed.query
                host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
                if port != 80:
                    host += f":{port}"
                upstream.sendall(
                    f"{method} {path} {version}\r\nHost: {host}\r\n".encode("ascii")
                    + b"".join(headers)
                    + (b"Connection: Upgrade\r\n" if upgrading else b"Connection: close\r\n")
                    + b"\r\n"
                )
            self._pipe(upstream)
        except (ValueError, UnicodeError):
            self._http_error(400)
        except OSError:
            return
        finally:
            if upstream is not None:
                upstream.close()


class LocalSocksProxyServer:
    """
    Local SOCKS5 server without authentication that forwards through an upstream SOCKS proxy.
    """

    handler_class = SocksBridgeHandler
    scheme = "socks5"

    def __init__(self, details: ProxyDetails, profile_name: Optional[str] = None):
        self._details = details
        self._server: Optional[_ProxyTCPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.port: Optional[int] = None
        self._logger = logging.LoggerAdapter(LOGGER, {"profile": profile_name or "-"})

    def start(self) -> str:
        if self._server:
            return f"{self.scheme}://127.0.0.1:{self.port}"
        try:
            self._server = _ProxyTCPServer(("127.0.0.1", 0), self.handler_class, self._details)
            self._server.logger = self._logger
            self.port = self._server.server_address[1]
        except Exception:
            raise
        self._logger.info(
            "Local proxy started on 127.0.0.1:%s (upstream %s://%s:%s)",
            self.port,
            self._details.scheme,
            self._details.host,
            self._details.port,
        )
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return f"{self.scheme}://127.0.0.1:{self.port}"

    def stop(self):
        if not self._server:
            return
        self._logger.info("Local proxy: stopping SOCKS bridge on 127.0.0.1:%s", self.port)
        self._server.stop_connections()
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        if self._thread:
            self._thread.join(timeout=1)
            self._thread = None


class LocalHttpProxyServer(LocalSocksProxyServer):
    """Loopback-only HTTP/CONNECT adapter for a selected SOCKS upstream."""

    handler_class = HttpSocksBridgeHandler
    scheme = "http"


def parse_proxy(proxy: str, profile_name: Optional[str] = None) -> Tuple[Optional[Dict[str, str]], Optional[ProxyDetails]]:
    """The proxy for a browser. What is not in one of the usual forms gets a second reading, the same as in the profiles."""
    found = _parse_usual(proxy)
    if found[1] is None and proxy:
        from app.services.proxy_text import proxy_line

        line = proxy_line(proxy)
        if line and line != proxy:
            return _parse_usual(line)
    return found


def _parse_usual(proxy: str) -> Tuple[Optional[Dict[str, str]], Optional[ProxyDetails]]:
    """
    Convert proxy string formats into Playwright/Camoufox proxy configuration.

    Supports formats like:
    * scheme://host:port
    * scheme://host:port:user:pass
    * scheme://user:pass@host:port
    """

    if not proxy:
        return None, None

    raw = proxy.strip()
    if not raw:
        return None, None

    def _build(scheme: str, host: str, port: str, username: Optional[str], password: Optional[str]):
        display_host = f"[{host}]" if ":" in host else host
        server = f"{scheme}://{display_host}:{port}"
        cfg: Dict[str, str] = {"server": server}
        if username:
            cfg["username"] = username
        if password:
            cfg["password"] = password
        return cfg

    if "://" not in raw:
        raw = "socks5://" + raw
    if raw.split("://", 1)[0].lower() not in {"http", "https", "socks4", "socks5"}:
        return None, None
    if "@" in raw or raw.split("://", 1)[1].startswith("["):
        try:
            parsed = urlparse(raw)
            host, port = parsed.hostname, parsed.port
        except ValueError:
            return None, None
        if not host or any(character.isspace() for character in host) or port is None or not 1 <= port <= 65535:
            return None, None
        username = unquote(parsed.username) if parsed.username is not None else None
        password = unquote(parsed.password) if parsed.password is not None else None
        details = ProxyDetails(
            scheme=parsed.scheme.lower(),
            host=host,
            port=port,
            username=username,
            password=password,
        )
        return _build(details.scheme, host, str(port), username, password), details

    try:
        scheme, rest = raw.split("://", 1)
    except ValueError:
        return None, None

    parts = rest.split(":")
    if len(parts) not in (2, 4):
        return None, None

    host, port = parts[0], parts[1]
    username = parts[2] if len(parts) == 4 else None
    password = parts[3] if len(parts) == 4 else None

    if not host or any(character.isspace() for character in host) or not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        return None, None

    details = ProxyDetails(
        scheme=scheme.lower(),
        host=host,
        port=int(port),
        username=username,
        password=password,
    )
    return _build(details.scheme, host, port, username, password), details


def proxy_display_address(proxy: str) -> str:
    value = str(proxy or "").strip()
    if not value:
        return "None"
    try:
        _, details = parse_proxy(value if "://" in value else "socks5://" + value)
    except ValueError:
        return "Invalid proxy"
    if details is None:
        return "Invalid proxy"
    host = f"[{details.host}]" if ":" in details.host else details.host
    return f"{details.scheme}://{host}:{details.port}"
