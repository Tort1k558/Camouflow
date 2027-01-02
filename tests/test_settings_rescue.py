"""Damaged settings of the browser come back; a dead proxy of the computer is stepped around."""
import json
import socket

import pytest

from app.core import dead_proxy, settings_rescue


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "Default").mkdir()
    for name in settings_rescue.FILES:
        (tmp_path / name).write_text(json.dumps({"key": name}), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("damage", [b"", b"\0" * 4096, b'{"key": "Loc', b"[1]"])
def test_a_damaged_file_comes_back(folder, damage):
    assert settings_rescue.mend(folder) == []
    for name in settings_rescue.FILES:
        (folder / name).write_bytes(damage)
    assert settings_rescue.mend(folder) == list(settings_rescue.FILES)
    assert [json.loads((folder / name).read_text(encoding="utf-8"))["key"] for name in settings_rescue.FILES] == list(settings_rescue.FILES)
    assert (folder / "Local State.damaged").read_bytes() == damage


def test_the_copy_is_the_latest_good_one(folder):
    settings_rescue.mend(folder)
    (folder / "Local State").write_text('{"key": "newer"}', encoding="utf-8")
    settings_rescue.mend(folder)
    (folder / "Local State").write_bytes(b"\0")
    settings_rescue.mend(folder)
    assert json.loads((folder / "Local State").read_text(encoding="utf-8")) == {"key": "newer"}


def test_without_a_copy_the_browser_starts_afresh(folder, tmp_path_factory):
    (folder / "Local State").write_bytes(b"\0")
    assert settings_rescue.mend(folder) == ["Local State"] and not (folder / "Local State").exists()
    assert settings_rescue.mend(tmp_path_factory.mktemp("empty")) == []


@pytest.fixture
def clean(monkeypatch):
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(dead_proxy, "_ours", False)
    monkeypatch.setattr(dead_proxy, "_through", "")
    monkeypatch.setattr(dead_proxy, "getproxies_registry", lambda: dead_proxy.getproxies())
    yield monkeypatch
    for name in ("NO_PROXY", "HTTP_PROXY", "HTTPS_PROXY"):
        dead_proxy.os.environ.pop(name, None)


def test_dead_then_alive(clean):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        clean.setattr(dead_proxy, "getproxies", lambda: {"http": f"http://127.0.0.1:{port}", "https": f"127.0.0.1:{port}"})
        assert dead_proxy.step_around() and dead_proxy.os.environ["NO_PROXY"] == "*"
        assert dead_proxy.step_around()  # still dead at the next look
        server.listen()
        assert not dead_proxy.step_around() and "NO_PROXY" not in dead_proxy.os.environ


@pytest.mark.parametrize("found", [{}, {"http": "http://proxy.office.example:3128"}, {"http": "http://127.0.0.1:bad"}])
def test_others_are_left_alone(clean, found):
    clean.setattr(dead_proxy, "getproxies", lambda: found)
    assert not dead_proxy.step_around() and "NO_PROXY" not in dead_proxy.os.environ


def test_a_choice_of_the_person_stays(clean):
    clean.setenv("NO_PROXY", "localhost")
    clean.setattr(dead_proxy, "getproxies", lambda: {"http": "http://127.0.0.1:9"})
    assert not dead_proxy.step_around() and dead_proxy.os.environ["NO_PROXY"] == "localhost"


STATE = {"os_crypt": {"encrypted_key": "RFBBUEk=", "audit_enabled": True}, "user": 1}


@pytest.mark.parametrize("left", [None, {"user": 2}, {"user": 2, "os_crypt": {"audit_enabled": True}}, {"user": 2, "os_crypt": None}])
def test_the_key_of_the_passwords_comes_back(folder, left):
    state = folder / "Local State"
    state.write_text(json.dumps(STATE), encoding="utf-8")
    settings_rescue.mend(folder)
    state.unlink() if left is None else state.write_text(json.dumps(left), encoding="utf-8")
    assert settings_rescue.mend(folder) == ["Local State"]
    now = json.loads(state.read_text(encoding="utf-8"))
    assert now["os_crypt"]["encrypted_key"] == "RFBBUEk=" and now["user"] == (1 if left is None else 2)
    assert settings_rescue.mend(folder) == []  # and the copy still has it
    state.unlink()
    assert settings_rescue.mend(folder) == ["Local State"] and "RFBBUEk=" in state.read_text(encoding="utf-8")


def test_another_key_is_not_replaced(folder):
    """An archive of the profile brings its own key together with its own passwords."""
    state = folder / "Local State"
    state.write_text(json.dumps(STATE), encoding="utf-8")
    settings_rescue.mend(folder)
    state.write_text(json.dumps({"os_crypt": {"encrypted_key": "bmV3"}}), encoding="utf-8")
    assert settings_rescue.mend(folder) == [] and "bmV3" in state.read_text(encoding="utf-8")


def test_a_new_profile_gets_no_files_from_nowhere(tmp_path):
    assert settings_rescue.mend(tmp_path) == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("answer, through", [(b"HTTP/1.1 200 OK\r\n\r\n", True), (b"\x05\xff", False)])
def test_socks_of_windows_does_not_stop_the_program(clean, answer, through):
    import threading

    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]

        def serve():
            while True:
                try:
                    line = server.accept()[0]
                    line.settimeout(1)
                    if line.recv(100):
                        line.sendall(answer)
                    line.close()
                except OSError:
                    return
        threading.Thread(target=serve, daemon=True).start()
        found = {"http": f"socks4://127.0.0.1:{port}", "https": f"socks4://127.0.0.1:{port}", "socks": f"socks://127.0.0.1:{port}"}
        clean.setattr(dead_proxy, "getproxies", lambda: found)
        clean.setattr(dead_proxy, "getproxies_registry", lambda: found)
        for _ in range(2):  # and at the next look
            assert dead_proxy.step_around() is not through
            assert dead_proxy.os.environ.get("HTTPS_PROXY") == (f"http://127.0.0.1:{port}" if through else None)
            assert dead_proxy.os.environ.get("NO_PROXY") == (None if through else "*")
        found.clear()  # the VPN program is closed
        assert not dead_proxy.step_around() and not {"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"} & set(dead_proxy.os.environ)


def test_urllib_forgets_a_proxy_that_is_gone(clean):
    import urllib.request

    clean.setattr(dead_proxy, "getproxies", lambda: {"http": "http://proxy.office.example:3128"})
    dead_proxy.step_around()
    clean.setattr(urllib.request, "_opener", object())
    dead_proxy.step_around()
    assert urllib.request._opener is not None  # nothing has changed
    clean.setattr(dead_proxy, "getproxies", lambda: {})
    dead_proxy.step_around()
    assert urllib.request._opener is None


@pytest.mark.parametrize("address, near", [("http://localhost:11434/v1", True), ("http://192.168.8.1/reboot", True), ("https://api.openai.com/v1", False)])
def test_what_is_near_is_asked_directly(address, near):
    from app.services import internet

    assert internet.settings_for(address) == ({"trust_env": False} if near else {})


def test_windows_is_read_again_after_a_step_around(monkeypatch, clean):
    """urllib tells only the marks of the environment as soon as there is one."""
    import urllib.request

    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        found = {"http": f"http://127.0.0.1:{server.getsockname()[1]}"}
        monkeypatch.setattr(dead_proxy, "getproxies_registry", lambda: dict(found))
        monkeypatch.setattr(dead_proxy, "getproxies", lambda: urllib.request.getproxies_environment() or dict(found))
        assert dead_proxy.step_around() and dead_proxy.step_around()
        server.listen()
        assert not dead_proxy.step_around() and "NO_PROXY" not in dead_proxy.os.environ
