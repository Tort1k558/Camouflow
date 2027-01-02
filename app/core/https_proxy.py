"""What a proxy really is, whatever was written in front of it.

Most lists have no type at all, and SOCKS5 was assumed: an HTTP proxy then looked as if it did not answer.

Sellers write it about two different things. Mostly it is an ordinary HTTP proxy that can open sites with HTTPS; rarely
the connection to the proxy itself is encrypted. So the server is asked first, and never with the password: whether it
speaks TLS or SOCKS5 and, if not, whether it answers as an HTTP proxy.

An encrypted one is reached through a pipe on this computer. Everything in the program and all browsers then see an
ordinary HTTP proxy at 127.0.0.1, and the way from here to the proxy is encrypted. The pipe adds no login of its own:
without the login of the proxy another program gets no further than on the internet.
"""

from __future__ import annotations

import queue
import select
import socket
import ssl
import threading
import time
from dataclasses import replace
from typing import Dict, Tuple

from .proxy_utils import ProxyDetails

SECONDS = 8
TLS_LATER_SECONDS = 2.5
ASK_SECONDS = 2.5
_lock = threading.Lock()
_known: Dict[Tuple[str, int, str], object] = {}  # by what was written: "http", "socks5", or the pipe to an encrypted one


def _connect(host: str, port: int) -> socket.socket:
    return socket.create_connection((host, port), timeout=SECONDS)


def _encrypted(host: str, port: int) -> ssl.SSLSocket:
    raw = _connect(host, port)
    try:
        return ssl.create_default_context().wrap_socket(raw, server_hostname=host)
    except BaseException:
        raw.close()
        raise


def _answers_as_socks5(host: str, port: int) -> bool:
    """Like the next one: an OSError means that nobody is there at all."""
    with _connect(host, port) as connection:
        try:
            connection.settimeout(ASK_SECONDS)
            connection.sendall(b"\x05\x02\x00\x02")  # the greeting: without a login or with one
            return connection.recv(1) == b"\x05"
        except OSError:
            return False


def _answers_as_http(host: str, port: int) -> bool:
    with _connect(host, port) as connection:
        try:
            connection.settimeout(ASK_SECONDS)
            connection.sendall(b"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
            answer = b""
            while len(answer) < 5:
                part = connection.recv(64)
                if not part:
                    break
                answer += part
            return answer.startswith(b"HTTP/")
        except OSError:
            return False


def _send(far: ssl.SSLSocket, data: bytes) -> None:
    rest = memoryview(data)
    while rest:
        try:
            rest = rest[far.send(rest):]
        except ssl.SSLWantWriteError:
            select.select([], [far], [], SECONDS)
        except ssl.SSLWantReadError:
            select.select([far], [], [], SECONDS)


def _speaks_tls(host: str, port: int) -> bool:
    """Both questions at once: a server that does not know TLS may keep silent instead of refusing."""
    answers: "queue.Queue[tuple]" = queue.Queue()

    def ask(name: str, question) -> None:
        try:
            answers.put((name, question(), None))
        except (ssl.SSLError, OSError, EOFError) as error:
            answers.put((name, False, error))

    def tls() -> bool:
        _encrypted(host, port).close()
        return True
    for name, question in (("tls", tls), ("http", lambda: _answers_as_http(host, port))):
        threading.Thread(target=ask, args=(name, question), daemon=True, name="https-proxy-question").start()
    results, wait, nobody = {}, SECONDS * 2 + 1.0, None
    while len(results) < 2:
        try:
            name, yes, error = answers.get(timeout=wait)
        except queue.Empty:
            break
        results[name] = yes
        if isinstance(error, ssl.SSLCertVerificationError):
            raise ConnectionError("The certificate of the proxy is not valid") from error
        nobody = error if name == "http" and error else nobody
        if name == "tls" and yes:
            return True
        if name == "http" and yes:
            wait = TLS_LATER_SECONDS  # servers with TLS often answer to plain words, too: with an error page
    if results.get("http"):
        return False
    if nobody:
        raise nobody
    raise ConnectionError("The proxy answers neither as HTTPS nor as HTTP")


class _Pipe:
    def __init__(self, host: str, port: int) -> None:
        self._target = (host, port)
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True, name="https-proxy").start()

    def _accept(self) -> None:
        while True:
            # The browsers know only this address: one connection that failed must not close it for all the others.
            try:
                client, _ = self._listener.accept()
            except OSError:
                if self._listener.fileno() < 0:
                    return
                time.sleep(0.05)
                continue
            try:
                threading.Thread(target=self._carry, args=(client,), daemon=True, name="https-proxy-connection").start()
            except RuntimeError:  # the computer has no room for one more thread now
                client.close()

    def _carry(self, client: socket.socket) -> None:
        with client:
            try:
                with _encrypted(*self._target) as far:
                    far.setblocking(False)
                    client.settimeout(None)
                    while True:
                        # What TLS has already decrypted is not seen by select.
                        ready = [far] if far.pending() else select.select([client, far], [], [])[0]
                        for source in ready:
                            try:
                                data = source.recv(65536)
                            except ssl.SSLWantReadError:  # a message of TLS itself, such as a session ticket
                                continue
                            if not data:
                                return
                            if source is far:
                                client.sendall(data)
                            else:
                                _send(far, data)
            except (OSError, ValueError):
                return


def _plain_kind(place: Tuple[str, int], written: str) -> str:
    """Raises OSError when nobody is there; empty when somebody is and says nothing known."""
    questions = {"socks5": _answers_as_socks5, "http": _answers_as_http}
    for kind in (written, *(other for other in questions if other != written)):
        if questions[kind](*place):
            _known[(*place, written)] = kind
            return kind
    return ""


def usable(details: ProxyDetails) -> ProxyDetails:
    """What the program can really connect to. Raises ConnectionError with words for a person."""
    if details.scheme not in {"http", "https", "socks5"}:
        return details
    place = (details.host, int(details.port))
    if details.scheme != "https":
        kind = _known.get((*place, details.scheme)) or _plain_kind(place, details.scheme)
        return details if kind in ("", details.scheme) else replace(details, scheme=str(kind))
    with _lock:
        kind = _known.get((*place, "https"))
        if kind is None:
            kind = _Pipe(*place) if _speaks_tls(*place) else "http"
            _known[(*place, "https")] = kind
    host, port = place if kind == "http" else ("127.0.0.1", kind.port)
    return ProxyDetails(scheme="http", host=host, port=port, username=details.username, password=details.password)
