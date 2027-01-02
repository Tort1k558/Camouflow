"""A proxy written as https:// gets the password only after it has shown what it is."""
import datetime
import ipaddress
import socket
import ssl
import threading

import pytest

from app.core import https_proxy as subject
from app.core.proxy_utils import ProxyDetails
from app.services import proxy_health

ANSWER = b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n"


@pytest.fixture(autouse=True)
def forget(monkeypatch):
    monkeypatch.setattr(subject, "_known", {})
    monkeypatch.setattr(subject, "SECONDS", 1)
    monkeypatch.setattr(subject, "TLS_LATER_SECONDS", 1)
    monkeypatch.setattr(subject, "ASK_SECONDS", 1)


def server(answer=ANSWER, context=None):
    """A proxy that keeps everything it was sent."""
    heard, listener = [], socket.create_server(("127.0.0.1", 0))

    def serve(client):
        try:
            client.settimeout(3)
            if context:
                client = context.wrap_socket(client, server_side=True)
            while True:
                data = client.recv(65536)
                if not data:
                    return
                heard.append(data)
                if answer and b"\r\n\r\n" in data:
                    client.sendall(answer)
                elif answer and not context:
                    client.close()  # what an HTTP proxy does with the first bytes of TLS
                    return
        except OSError:
            pass

    def accept():
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(client,), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    return listener.getsockname()[1], heard


def written(port, scheme="https"):
    return ProxyDetails(scheme, "127.0.0.1", port, "synthetic-user", "synthetic-secret")


def test_an_ordinary_proxy_that_its_seller_calls_https():
    port, heard = server()
    found = subject.usable(written(port))
    assert (found.scheme, found.host, found.port, found.password) == ("http", "127.0.0.1", port, "synthetic-secret")
    assert heard and b"synthetic" not in b"".join(heard) and b"authorization" not in b"".join(heard).lower()
    count = len(heard)
    assert subject.usable(written(port)) == found and len(heard) == count  # asked once


def test_socks4_is_not_touched():
    details = written(1, "socks4")
    assert subject.usable(details) is details


def socks5():
    """A SOCKS5 proxy: answers its greeting and nothing else."""
    heard, listener = [], socket.create_server(("127.0.0.1", 0))

    def accept():
        while True:
            client, _ = listener.accept()
            with client:
                client.settimeout(2)
                try:
                    data = client.recv(100)
                    heard.append(data)
                    if data[:1] == b"\x05":
                        client.sendall(b"\x05\x02")
                except OSError:
                    pass
    threading.Thread(target=accept, daemon=True).start()
    return listener.getsockname()[1], heard


@pytest.mark.parametrize("make, real", [(server, "http"), (socks5, "socks5")])
@pytest.mark.parametrize("said", ["http", "socks5"])
def test_the_type_is_what_the_server_speaks(make, real, said):
    port, heard = make()
    details = written(port, said)
    found = subject.usable(details)
    assert found.scheme == real and (found.host, found.port, found.password) == (details.host, port, "synthetic-secret")
    assert b"synthetic" not in b"".join(heard)
    count = len(heard)
    assert subject.usable(details) == found and len(heard) == count


def test_nobody_there_and_an_unknown_answer():
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    with pytest.raises(OSError):
        subject.usable(written(port, "http"))
    port, _ = server(answer=b"")
    details = written(port, "socks5")
    assert subject.usable(details) is details  # a slow one is tried as it was written


def test_a_server_that_says_nothing_never_gets_the_password():
    port, heard = server(answer=b"")
    with pytest.raises(ConnectionError, match="neither"):
        subject.usable(written(port))
    ok, _, error, _ = proxy_health.probe_proxy_endpoint(f"https://synthetic-user:synthetic-secret@127.0.0.1:{port}")
    assert not ok and "synthetic" not in error and b"synthetic" not in b"".join(heard)


@pytest.fixture
def certificate(tmp_path):
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "proxy.test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256()))
    path = tmp_path / "proxy.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
                     + made.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    return context, made.public_bytes(serialization.Encoding.PEM).decode()


def test_an_encrypted_proxy_is_reached_through_the_pipe(certificate, monkeypatch):
    context, trusted = certificate
    port, heard = server(context=context)
    monkeypatch.setattr(subject.ssl, "create_default_context", lambda: _trusting(trusted))
    found = subject.usable(written(port))
    assert found.scheme == "http" and found.host == "127.0.0.1" and found.port != port and subject.usable(written(port)) == found
    with socket.create_connection((found.host, found.port), 3) as client:
        client.sendall(b"CONNECT shop.test:443 HTTP/1.1\r\nProxy-Authorization: x\r\n\r\n")
        assert client.recv(100).startswith(b"HTTP/1.1 407")
    assert heard[-1].startswith(b"CONNECT shop.test:443")


def _trusting(trusted):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=trusted)
    return context


def test_a_certificate_nobody_vouches_for_is_refused(certificate):
    port, heard = server(context=certificate[0])
    with pytest.raises(ConnectionError, match="certificate"):
        subject.usable(written(port))
    assert not heard


def test_a_message_of_tls_itself_does_not_stop_the_pipe(certificate, monkeypatch):
    """A server with TLS 1.3 sends tickets right after the handshake; the pipe took them for an answer and waited."""
    context, trusted = certificate
    context.num_tickets = 8
    port, heard = server(context=context)
    monkeypatch.setattr(subject.ssl, "create_default_context", lambda: _trusting(trusted))
    found = subject.usable(written(port))
    for _ in range(5):
        with socket.create_connection((found.host, found.port), 3) as client:
            client.settimeout(2)
            threading.Event().wait(0.3)  # the tickets arrive before the browser says anything
            client.sendall(b"CONNECT shop.test:443 HTTP/1.1\r\n\r\n")
            assert client.recv(100).startswith(b"HTTP/1.1 407")


def test_much_data_in_both_directions(certificate, monkeypatch):
    context, trusted = certificate
    port, _ = server(answer=b"HTTP/1.1 200 OK\r\n\r\n" + b"x" * 3_000_000, context=context)
    monkeypatch.setattr(subject.ssl, "create_default_context", lambda: _trusting(trusted))
    found = subject.usable(written(port))
    with socket.create_connection((found.host, found.port), 5) as client:
        client.sendall(b"y" * 2_000_000 + b"\r\n\r\n")
        got = 0
        while got < 3_000_019:
            part = client.recv(65536)
            assert part
            got += len(part)


def test_a_tls_server_that_also_answers_to_plain_words(certificate, monkeypatch):
    """nginx tells "The plain HTTP request was sent to HTTPS port": it must not get the password in plain text."""
    context, trusted = certificate
    monkeypatch.setattr(subject.ssl, "create_default_context", lambda: _trusting(trusted))
    port, _ = server(context=context)
    monkeypatch.setattr(subject, "_answers_as_http", lambda *_: True)
    assert subject.usable(written(port)).port != port


@pytest.mark.parametrize("trouble", ["network", "thread"])
def test_one_failure_does_not_close_the_pipe_for_everyone(monkeypatch, trouble):
    """After it every open profile would have a proxy at an address where nobody answers."""
    pipe = subject._Pipe.__new__(subject._Pipe)
    real, failures, carried = socket.create_server(("127.0.0.1", 0)), [1], threading.Event()

    class Listener:
        fileno = staticmethod(real.fileno)

        def accept(self):
            if trouble == "network" and failures:
                failures.pop()
                raise ConnectionResetError(10054, "reset")
            return real.accept()

    class Thread(threading.Thread):
        def start(self):
            if trouble == "thread" and self.name == "https-proxy-connection" and failures:
                failures.pop()
                raise RuntimeError("can't start new thread")
            super().start()

    pipe._listener = Listener()
    pipe._carry = lambda client: (client.close(), carried.set())
    threading.Thread(target=pipe._accept, daemon=True).start()
    monkeypatch.setattr(subject.threading, "Thread", Thread)
    for _ in range(2):
        socket.create_connection(real.getsockname(), timeout=2).close()
    assert carried.wait(3) and not failures
    real.close()
