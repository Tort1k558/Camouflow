import asyncio
import hashlib
import io
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core import engine_download as subject

BODY = bytes(range(256)) * 8000
SHA = hashlib.sha256(BODY).hexdigest()


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        requests, drops, status, etag, ranges = [], 0, 200, '"one"', True

        def do_GET(self):
            start = 0
            wanted = self.headers.get("Range")
            Handler.requests.append(wanted)
            if Handler.status != 200:
                self.send_response(Handler.status)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if wanted and Handler.ranges and self.headers.get("If-Range") == Handler.etag:
                start = int(wanted[6:-1])
                self.send_response(206)
            else:
                self.send_response(200)
            data = BODY[start:]
            self.send_header("Content-Length", str(len(data)))
            self.send_header("ETag", Handler.etag)
            self.end_headers()
            if Handler.drops:
                Handler.drops -= 1
                data = data[:len(data) // 2]
                self.close_connection = True
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    instance = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{instance.server_port}/browser.zip", Handler
    instance.shutdown()
    instance.server_close()


def fetch(url, sha256=SHA):
    output, pauses = io.BytesIO(), []
    with subject.preparing("camoufox"):
        subject.fetch("camoufox", url, output, sha256, pauses.append)
        last = subject.state("camoufox")
    assert subject.state() == {}
    return output, pauses, last


def test_progress_is_visible_and_disappears(server, monkeypatch):
    seen = []
    monkeypatch.setattr(subject, "_listeners", [lambda: seen.append(subject.state().get("stage"))])
    output, _, last = fetch(server[0])
    assert output.read() == BODY and last["stage"] == "Unpacking"
    assert seen[0] == "Downloading" and seen[-3:] == ["Checking", "Unpacking", None]


def test_lost_connection_continues_from_the_same_place(server):
    server[1].drops = 2
    output, pauses, _ = fetch(server[0])
    assert output.read() == BODY and len(pauses) == 2
    first, second, third = server[1].requests
    places = [int(value[6:-1]) for value in (second, third)]
    # An incomplete last block is fetched again.
    assert first is None and len(BODY) // 2 - subject.CHUNK <= places[0] <= len(BODY) // 2 < places[1] < len(BODY)


def test_server_that_cannot_continue_starts_over(server):
    server[1].drops, server[1].ranges = 1, False
    output, _, _ = fetch(server[0])
    assert output.read() == BODY


def test_wrong_file_is_refused(server):
    with pytest.raises(RuntimeError, match="differs from the published"):
        fetch(server[0], "0" * 64)
    assert subject.state() == {}


def test_absent_file_is_reported_at_once(server):
    server[1].status = 404
    with pytest.raises(RuntimeError, match="answered 404"):
        fetch(server[0])
    assert len(server[1].requests) == 1


def test_no_connection_is_explained(server):
    server[1].status = 503
    with pytest.raises(RuntimeError, match="Check the internet connection"):
        fetch(server[0])
    assert len(server[1].requests) == subject.ATTEMPTS


def test_two_profiles_share_one_preparation():
    order = []

    def work(name):
        with subject.preparing("cloakbrowser"):
            order.append(name + " in")
            time.sleep(0.05)
            order.append(name + " out")
    threads = [threading.Thread(target=work, args=(name,)) for name in "ab"]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert order in (["a in", "a out", "b in", "b out"], ["b in", "b out", "a in", "a out"])


def test_stopping_does_not_wait_for_the_download():
    release = threading.Event()

    async def main():
        task = asyncio.create_task(subject.in_background(lambda: release.wait(20)))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    started = time.monotonic()
    asyncio.run(main())
    assert time.monotonic() - started < 5
    release.set()


def test_result_and_error_reach_the_caller():
    assert asyncio.run(subject.in_background(lambda: 7)) == 7
    with pytest.raises(ZeroDivisionError):
        asyncio.run(subject.in_background(lambda: 1 / 0))
