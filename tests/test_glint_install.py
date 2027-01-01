import sys
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core import glint_install
from app.core.glint_install import GlintRelease, resolve_executable
from app.core.native import distribution

PAYLOAD = bytes(range(256)) * 12000


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        failures = 0
        body = PAYLOAD
        break_after = 0  # bytes of one answer, then the connection is closed
        resumes = True
        asked = []

        def do_GET(self):
            if Handler.failures:
                Handler.failures -= 1
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            wanted = self.headers.get("Range", "")
            Handler.asked.append(wanted)
            start = int(wanted[6:-1]) if wanted and Handler.resumes else 0
            self.send_response(206 if start else 200)
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(Handler.body) - 1}/{len(Handler.body)}")
            self.send_header("Content-Length", str(len(Handler.body) - start))
            self.end_headers()
            self.wfile.write(Handler.body[start:start + Handler.break_after] if Handler.break_after else Handler.body[start:])

        def log_message(self, *args):
            pass

    instance = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{instance.server_port}/glint.tar.gz", Handler
    instance.shutdown()
    instance.server_close()


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(glint_install, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(glint_install, "_pause", lambda seconds: None)
    monkeypatch.setattr(glint_install, "UNREACHABLE", threading.Event())
    calls = []

    def install_archive(self, archive, digest):
        calls.append((archive.read_bytes(), digest))
        release = self.root / "releases" / digest
        release.mkdir(parents=True)
        (release / "chrome.exe").write_bytes(b"browser")
        (release / "native-release.json").write_text(json.dumps({"chromium_version": "159.0.1.2", "executable": "chrome.exe"}), encoding="utf-8")
        return {"release_sha256": digest}

    async def activate(self, digest):
        current = self.root / "current.json"
        previous = json.loads(current.read_text(encoding="utf-8"))["active"] if current.exists() else None
        current.write_text(json.dumps({"active": digest, "previous": previous}), encoding="utf-8")

    monkeypatch.setattr(distribution.NativeBinaryStore, "install_archive", install_archive)
    monkeypatch.setattr(distribution.NativeBinaryStore, "activate", activate)
    return tmp_path, calls


def published(url, payload=PAYLOAD, **changes):
    return GlintRelease(**{"version": "159.0.1.2", "url": url, "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload), **changes})


def leftovers(root):
    return list((root / "engines").glob("glint-download-*"))


def test_install_makes_the_browser_the_default(server, workspace):
    root, calls = workspace
    with pytest.raises(ValueError, match="press Install"):
        resolve_executable({})
    seen = []
    result = glint_install.install(lambda done, total: seen.append((done, total)), release=published(server[0]))
    assert calls[0][0] == PAYLOAD and result["version"] == "159.0.1.2"
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))
    assert resolve_executable({}) == result["executable"] and resolve_executable({"binary_source": "managed", "binary_store": ""}) == result["executable"]
    assert leftovers(root) == []


def test_own_build_wins_over_the_installed_one(server, workspace):
    glint_install.install(release=published(server[0]))
    own = workspace[0] / "own.exe"
    own.write_bytes(b"own")
    assert resolve_executable({"executable_path": str(own)}) == own


@pytest.mark.parametrize("changes", [{"sha256": "0" * 64}, {"size": 100}, {"size": len(PAYLOAD) + 1}])
def test_changed_package_is_refused(server, workspace, changes):
    with pytest.raises(ValueError, match="published"):
        glint_install.install(release=published(server[0], **changes))
    assert workspace[1] == [] and glint_install.installed() is None and leftovers(workspace[0]) == []


def test_only_https_is_accepted(workspace):
    with pytest.raises(ValueError, match="HTTPS"):
        glint_install.install(release=published("http://example.com/glint.tar.gz"))


def test_temporary_server_errors_are_retried(server, workspace):
    server[1].failures = 2
    assert glint_install.install(release=published(server[0]))
    server[1].failures = glint_install.ATTEMPTS
    with pytest.raises(OSError, match="Cannot download"):
        glint_install.install(release=published(server[0]))


def test_cancel_leaves_nothing_behind(server, workspace):
    with pytest.raises(glint_install.Cancelled):
        glint_install.install(cancelled=lambda: True, release=published(server[0]))
    assert workspace[1] == [] and leftovers(workspace[0]) == []


def test_update_keeps_the_previous_version_only(server, workspace):
    digests = []
    for number in range(3):
        server[1].body = PAYLOAD + bytes([number])
        release = published(server[0], server[1].body)
        glint_install.install(release=release)
        digests.append(release.sha256)
    kept = {path.name for path in (glint_install.store_directory() / "releases").iterdir()}
    assert kept == set(digests[1:]) and glint_install.installed()["sha256"] == digests[2]


@pytest.mark.parametrize("content", ["", "{}", '{"active": null}', '{"active": "../../x"}', '{"active": 5}'])
def test_damaged_store_means_not_installed(workspace, content):
    root = glint_install.store_directory()
    root.mkdir(parents=True)
    (root / "current.json").write_text(content, encoding="utf-8")
    assert glint_install.installed() is None


def test_app_without_a_package_explains_itself(workspace, monkeypatch):
    monkeypatch.setattr(glint_install, "RELEASE", None)
    with pytest.raises(ValueError, match="no Glint package"):
        glint_install.install()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows refuses to move a folder with an open file")
def test_an_antivirus_reading_the_new_files_only_delays_the_installation(tmp_path):
    folder = tmp_path / "payload"
    folder.mkdir()
    (folder / "chrome.dll").write_bytes(b"x")
    scanner = (folder / "chrome.dll").open("rb")
    timer = threading.Timer(1.2, scanner.close)
    timer.start()
    glint_install._wait_until_movable(folder, 15)
    timer.join()
    assert [path.name for path in tmp_path.iterdir()] == ["payload"] and (folder / "chrome.dll").read_bytes() == b"x"
    with (folder / "chrome.dll").open("rb"), pytest.raises(OSError, match="antivirus"):
        glint_install._wait_until_movable(folder, 0.6)


def test_a_broken_download_goes_on(server, workspace, monkeypatch):
    monkeypatch.setattr(glint_install, "CHUNK", 100_000)
    server[1].break_after = 250_000
    stages, seen = [], []
    result = glint_install.install(lambda done, total: seen.append(done), stages.append, release=published(server[0]))
    assert result and workspace[1][0][0] == PAYLOAD
    assert len(server[1].asked) > glint_install.ATTEMPTS and server[1].asked[1].startswith("bytes=") and seen == sorted(seen)
    assert stages[:2] == ["Downloading", "Reconnecting"]


def test_a_server_that_cannot_continue_is_not_asked_for_ever(server, workspace, monkeypatch):
    monkeypatch.setattr(glint_install, "CHUNK", 100_000)
    server[1].break_after, server[1].resumes = 250_000, False
    with pytest.raises(OSError, match="Cannot download"):
        glint_install.install(release=published(server[0]))
    assert len(server[1].asked) <= glint_install.ATTEMPTS + 1


def test_a_program_closed_in_the_middle_goes_on_at_the_next_start(server, workspace, monkeypatch):
    monkeypatch.setattr(glint_install, "CHUNK", 100_000)
    monkeypatch.setattr(glint_install, "CLOSING", threading.Event())
    old = workspace[0] / "engines"
    (old / "glint" / "native-install-x").mkdir(parents=True)
    (old / "glint-download-old.tmp").write_bytes(b"x")
    done = []
    glint_install.CLOSING.set()
    with pytest.raises(glint_install.Cancelled):
        glint_install.install(lambda have, total: done.append(have), cancelled=lambda: bool(done and done[-1] >= 200_000), release=published(server[0]))
    part, = leftovers(workspace[0])
    assert part.stat().st_size >= 200_000 and not (old / "glint" / "native-install-x").exists()
    seen = []
    assert glint_install.install(lambda have, total: seen.append(have), release=published(server[0]))
    assert seen[0] > 200_000 and server[1].asked[-1].startswith("bytes=") and workspace[1][0][0] == PAYLOAD and leftovers(workspace[0]) == []


def test_a_file_downloaded_by_the_person_is_installed_without_the_network(workspace, tmp_path):
    root, calls = workspace
    mine = tmp_path / "from another computer.tar.gz"
    mine.write_bytes(PAYLOAD)
    result = glint_install.install(release=published("https://127.0.0.1:1/never"), source=mine)
    assert result["version"] == "159.0.1.2" and calls[0][0] == PAYLOAD
    assert mine.read_bytes() == PAYLOAD and leftovers(root) == []


@pytest.mark.parametrize("content", [b"another file", PAYLOAD[:-1] + b"x"], ids=["short", "same size"])
def test_another_file_is_refused_and_a_begun_download_stays(workspace, tmp_path, content):
    root, calls = workspace
    release = published("https://127.0.0.1:1/never")
    begun = root / "engines" / f"glint-download-{release.sha256[:16]}.part"
    begun.parent.mkdir(parents=True)
    begun.write_bytes(b"begun")
    mine = tmp_path / "x.gz"
    mine.write_bytes(content)
    with pytest.raises(ValueError, match="not the Glint file"):
        glint_install.install(release=release, source=mine)
    assert not calls and mine.read_bytes() == content and begun.read_bytes() == b"begun"


def test_the_program_remembers_that_the_network_gives_nothing_until_the_file_is_here(server, workspace, tmp_path):
    server[1].failures = 99
    release = published(server[0])
    with pytest.raises(OSError, match="Cannot download"):
        glint_install.install(release=release)
    assert glint_install.UNREACHABLE.is_set()
    mine = tmp_path / "x.gz"
    mine.write_bytes(PAYLOAD)
    glint_install.install(release=release, source=mine)
    assert not glint_install.UNREACHABLE.is_set()
