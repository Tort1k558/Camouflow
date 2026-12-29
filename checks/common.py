"""What both checks need: a throwaway data folder, the browser Glint and a small page."""
import logging
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["CAMOUFLOW_DATA_DIR"] = tempfile.mkdtemp(prefix="camouflow-check-")  # your own profiles are not touched

from app.core import glint_install  # noqa: E402
from app.core.browser_interface import BrowserInterface  # noqa: E402
from app.storage import db  # noqa: E402

logging.disable(logging.CRITICAL)
db.init_db()


def glint() -> Path:
    """GLINT_EXE, or the browser that the program itself downloads: the same file that every user gets."""
    if os.environ.get("GLINT_EXE"):
        return Path(os.environ["GLINT_EXE"]).resolve()
    if glint_install.installed() is None:
        print("Downloading Glint, about 200 MB...", flush=True)
        glint_install.install()
    found = glint_install.installed()
    print("Glint is built on Chromium", found["version"], flush=True)
    return found["executable"]


def browser(name: str, executable: Path, proxy: str = "") -> BrowserInterface:
    """A profile, opened exactly as the program opens it."""
    return BrowserInterface(name, proxy=proxy, keep_browser_open=False, browser_engine="native",
                            browser_settings={"headless": False, "executable_path": str(executable)})


def serve(page: bytes) -> str:
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://localhost:{server.server_port}/"


def finish(good: bool, unsure: str = "") -> None:
    if good and unsure:
        print(unsure)
    print("RESULT", "FAIL" if not good else "UNSURE" if unsure else "PASS", flush=True)
    os._exit(0 if good and not unsure else 1)  # threads that listen to the network would keep the script alive
