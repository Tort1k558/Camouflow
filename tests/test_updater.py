import hashlib
import io
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app import updater
from app.updater import Release, UpdateError

BASE = "https://github.com/Tort1k558/Camouflow/releases/"


def described(**changes):
    asset = {"name": "CamouFlow-v1.2.3-windows.zip", "digest": "sha256:" + "a" * 64, "size": 5, "browser_download_url": BASE + "download/v1.2.3/CamouFlow-v1.2.3-windows.zip"}
    data = {"tag_name": "v1.2.3", "name": "Title", "body": "Notes", "html_url": BASE + "tag/v1.2.3", "assets": [{**asset, **changes.pop("asset", {})}]}
    return {**data, **changes}


def test_release_description():
    release = updater.parse_release(described())
    assert (release.version, release.sha256, release.size) == ("1.2.3", "a" * 64, 5)


@pytest.mark.parametrize("change", [{"tag_name": "glint-159.0.8154.113"}, {"tag_name": ""}, {"assets": []}, {"html_url": "https://evil.example"},
                                    {"asset": {"digest": None}}, {"asset": {"digest": "sha256:x"}}, {"asset": {"size": 0}}, {"asset": {"size": "5"}},
                                    {"asset": {"browser_download_url": "https://evil.example/a.zip"}}, {"asset": {"name": "other.zip"}}])
def test_unexpected_release_is_refused(change):
    with pytest.raises(UpdateError):
        updater.parse_release(described(**change))


def test_versions_are_compared_as_numbers():
    assert updater.version_key("v0.4.10") > updater.version_key("0.4.9") and updater.version_key("0.5.0") > updater.version_key("0.4.99")


def package(extra=(), version="9.9.9"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in (("CamouFlow/CamouFlow.exe", version), ("CamouFlow/_internal/lib.dll", "new library"), *extra):
            archive.writestr(name, text)
    return data.getvalue()


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "CamouFlow"
    for name, text in (("CamouFlow.exe", "old"), ("_internal/lib.dll", "old library"), ("_internal/removed.dll", "x"), ("settings/accounts.json", "profiles"),
                       ("profiles/Shop/cookies", "cookie"), ("scenaries/mine.json", "scenario"), ("my notes.txt", "user file")):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def contents(root):
    return {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8") for path in root.rglob("*") if path.is_file() and updater.FOLDER not in path.parts and "logs" not in path.parts}


USER_FILES = {"settings/accounts.json": "profiles", "profiles/Shop/cookies": "cookie", "scenaries/mine.json": "scenario", "my notes.txt": "user file"}
OLD = {"CamouFlow.exe": "old", "_internal/lib.dll": "old library", "_internal/removed.dll": "x", **USER_FILES}
NEW = {"CamouFlow.exe": "9.9.9", "_internal/lib.dll": "new library", **USER_FILES}


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        body = package()

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(Handler.body)))
            self.end_headers()
            self.wfile.write(Handler.body)

        def log_message(self, *args):
            pass

    instance = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=instance.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{instance.server_port}/a.zip", Handler
    instance.shutdown()
    instance.server_close()


@pytest.fixture(autouse=True)
def starts(monkeypatch):
    monkeypatch.setattr(updater, "_report_version", lambda program, work: program.read_text(encoding="utf-8"))


def release(server, **changes):
    body = server[1].body
    return Release(**{"version": "9.9.9", "title": "", "notes": "", "page": "", "url": server[0], "sha256": hashlib.sha256(body).hexdigest(), "size": len(body), **changes})


def test_update_replaces_only_the_program(server, folder):
    program = updater.prepare(release(server), folder, "0.4.14")
    assert contents(folder) == OLD
    updater.replace(folder, program.parent, patience=0)
    assert contents(folder) == NEW
    updater.clean_up(folder)
    assert contents(folder) == NEW and not (folder / updater.FOLDER).exists()


@pytest.mark.parametrize("change,problem", [({"sha256": "0" * 64}, "differs"), ({"size": 10}, "differs"), ({"version": "9.9.8"}, "another version"), ({"version": "0.4.14"}, "already")])
def test_wrong_package_changes_nothing(server, folder, change, problem):
    with pytest.raises(UpdateError, match=problem):
        updater.prepare(release(server, **change), folder, "0.4.14")
    assert contents(folder) == OLD and not (folder / updater.FOLDER).exists()


@pytest.mark.parametrize("name", ["CamouFlow/settings/accounts.json", "../evil.exe", "CamouFlow/../../evil.exe", "Other/file", "CamouFlow/_internal/../../../evil"])
def test_package_cannot_reach_user_files(server, folder, name):
    server[1].body = package([(name, "bad")])
    with pytest.raises(UpdateError, match="unexpected"):
        updater.prepare(release(server), folder, "0.4.14")
    assert contents(folder) == OLD and not list(folder.parent.glob("evil*"))


def test_version_that_does_not_start_is_not_installed(server, folder, monkeypatch):
    def broken(program, work):
        raise UpdateError("does not start")
    monkeypatch.setattr(updater, "_report_version", broken)
    with pytest.raises(UpdateError, match="does not start"):
        updater.prepare(release(server), folder, "0.4.14")
    assert contents(folder) == OLD


@pytest.mark.parametrize("failing", ["copytree", "copy2"])
def test_interrupted_replacement_restores_the_old_version(server, folder, monkeypatch, failing):
    program = updater.prepare(release(server), folder, "0.4.14")

    def fail(source, target, *args, **kwargs):
        if failing == "copytree":
            Path(target).mkdir()
            (Path(target) / "partial").write_text("x", encoding="utf-8")
        raise OSError("disk full")
    monkeypatch.setattr(updater.shutil, failing, fail)
    with pytest.raises(OSError, match="disk full"):
        updater.replace(folder, program.parent, patience=0)
    assert contents(folder) == OLD


def test_locked_program_keeps_the_old_version(server, folder, monkeypatch):
    program, original = updater.prepare(release(server), folder, "0.4.14"), Path.rename

    def locked(self, target):
        if self == folder / updater.PROGRAM:
            raise PermissionError("in use")
        return original(self, target)
    monkeypatch.setattr(Path, "rename", locked)
    with pytest.raises(PermissionError):
        updater.replace(folder, program.parent, patience=0)
    monkeypatch.undo()
    assert contents(folder) == OLD


def test_cancelling_leaves_nothing(server, folder):
    with pytest.raises(UpdateError, match="cancelled"):
        updater.prepare(release(server), folder, "0.4.14", cancelled=lambda: True)
    assert contents(folder) == OLD and not (folder / updater.FOLDER).exists()


def test_only_a_prepared_update_can_replace_files(folder, monkeypatch, tmp_path):
    monkeypatch.setattr(updater.sys, "executable", str(tmp_path / "elsewhere" / "CamouFlow.exe"))
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("must not start anything"))
    assert updater.apply_update(folder, 0) == 1 and contents(folder) == OLD


def test_source_checkout_does_not_update_itself():
    assert updater.installation() is None


def test_skipped_versions_are_told_from_the_newest():
    release = updater.Release("0.10.12", "t", "only the last", "p", "u", "s", 1)
    body = lambda text: f"{text}\r\n\r\nVerification: tests\r\n\r\nSHA-256 of x"  # noqa: E731
    data = [{"tag_name": "glint-159.0.8154.113-r4", "body": "browser"}, {"tag_name": "v0.10.9", "body": body("nine")}, {"tag_name": "v0.10.12", "body": body("twelve")},
            {"tag_name": "v0.10.13", "body": "not out yet"}, {"tag_name": "v0.10.11", "body": body("eleven"), "draft": True}, {"tag_name": "v0.10.8", "body": "had it"}, {}]
    assert updater.skipped_notes(release, "0.10.8", data) == "### 0.10.12\n\ntwelve\n\n### 0.10.9\n\nnine"
    assert updater.skipped_notes(release, "0.10.9", data) == "" and updater.skipped_notes(release, "0.10.8", {"message": "limit"}) == ""
    long = [{"tag_name": f"v0.9.{n}", "body": "x" * 9000} for n in range(9)] + data[2:3]
    text = updater.skipped_notes(release, "0.8.0", long)
    assert len(text) <= 40000 and text.startswith("### 0.10.12") and text.endswith("x" * 9000)


def test_russian_descriptions():
    body = "new\r\n\r\nVerification: x\r\n\r\nSHA-256 of a: b\r\n\r\n<!-- ru -->\r\n\u043d\u043e\u0432\u043e\u0435\r\n"
    assert updater.russian(body) == "\u043d\u043e\u0432\u043e\u0435" and updater.russian("new") == updater.russian(None) == ""
    release = updater.Release("1.0.2", "t", "n", "p", "u", "s", 1)
    data = [{"tag_name": "v1.0.2", "body": body}, {"tag_name": "v1.0.1", "body": "old\n\nVerification: y"}]
    assert updater.skipped_notes(release, "1.0.0", data, True) == "### 1.0.2\n\n\u043d\u043e\u0432\u043e\u0435\n\n### 1.0.1\n\nold"
    assert updater.skipped_notes(release, "1.0.0", data) == "### 1.0.2\n\nnew\n\n### 1.0.1\n\nold"
    assert updater.parse_release({**described(), "body": body}).notes_ru == "\u043d\u043e\u0432\u043e\u0435"


def pages(monkeypatch, **changes):
    """GitHub with an exhausted API and working pages."""
    import httpx

    name = "CamouFlow-v1.0.2-windows.zip"
    answers = {updater.LATEST: httpx.Response(403), updater.RECENT: httpx.Response(403), BASE + "latest": httpx.Response(302, headers={"location": BASE + "tag/v1.0.2"}),
               BASE + f"download/v1.0.2/{name}.sha256": httpx.Response(200, text="A" * 64 + f"  {name}\n"), BASE + f"download/v1.0.2/{name}": httpx.Response(200, headers={"content-length": "7"}),
               f"https://raw.githubusercontent.com/{updater.REPOSITORY}/v1.0.2/CHANGELOG.md": httpx.Response(200, text="# x\n\n## 1.0.2 - 2026-12-29\n\nnew\n\n## 1.0.1 - 2026-12-28\n\nold\n\n## 1.0.0 - x\n\nfirst\n"),
               f"https://raw.githubusercontent.com/{updater.REPOSITORY}/v1.0.2/docs/CHANGELOG.ru.md": httpx.Response(200, text="## 1.0.2\n\n\u043d\u043e\u0432\u043e\u0435\n")}
    answers.update({(BASE + key if key == "latest" else BASE + f"download/v1.0.2/{name}{key}"): value for key, value in changes.items()})

    def answer(request):
        found = answers.get(str(request.url), httpx.Response(404))
        return httpx.Response(found.status_code, headers=found.headers, content=found.content)
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **options: real(transport=httpx.MockTransport(answer), **options))
    monkeypatch.setattr(httpx, "get", lambda url, **options: real(transport=httpx.MockTransport(answer), follow_redirects=options.pop("follow_redirects", False)).get(url, headers=options.get("headers")))


def test_an_update_is_found_without_the_api(monkeypatch):
    pages(monkeypatch)
    release = updater.latest_release()
    assert (release.version, release.sha256, release.size, release.notes_ru) == ("1.0.2", "a" * 64, 7, "\u043d\u043e\u0432\u043e\u0435")
    told = updater.with_skipped(release, "1.0.0")
    assert told.notes == "### 1.0.2\n\nnew\n\n### 1.0.1\n\nold" and told.notes_ru.startswith("### 1.0.2\n\n\u043d\u043e\u0432\u043e\u0435")


def test_pages_that_say_something_else_offer_nothing(monkeypatch):
    import httpx

    wrong = [{"latest": httpx.Response(302, headers={"location": "https://evil.example/tag/v9.9.9"})}, {"latest": httpx.Response(200)},
             {"latest": httpx.Response(302, headers={"location": BASE + "tag/glint-159"})}, {".sha256": httpx.Response(200, text="A" * 64 + "  other.zip")},
             {".sha256": httpx.Response(200, text="x  CamouFlow-v1.0.2-windows.zip")}, {".sha256": httpx.Response(404)}, {"": httpx.Response(404)}, {"": httpx.Response(200)}]
    for change in wrong:
        with monkeypatch.context() as patch:
            pages(patch, **change)
            with pytest.raises(updater.UpdateError):
                updater.latest_release()


def mine(body, **changes):
    return Release(**{"version": "9.9.9", "title": "", "notes": "", "page": "", "url": "http://127.0.0.1:1/never", "sha256": hashlib.sha256(body).hexdigest(), "size": len(body), **changes})


def test_a_file_downloaded_by_the_person_is_prepared_without_the_network(folder, tmp_path):
    body, chosen = package(), tmp_path / "from another computer.zip"
    chosen.write_bytes(body)
    program = updater.prepare(mine(body), folder, "1.0.0", source=chosen)
    assert program.read_text(encoding="utf-8") == "9.9.9" and chosen.read_bytes() == body and contents(folder) == OLD


def test_another_file_never_becomes_the_program(folder, tmp_path):
    body, chosen = package(), tmp_path / "other.zip"
    started = folder / updater.FOLDER / "kept"
    started.parent.mkdir()
    started.touch()
    for other in (body[:-1] + b"x", b"short", package(version="8.8.8")):
        chosen.write_bytes(other)
        with pytest.raises(UpdateError, match="This is not the file of CamouFlow 9.9.9"):
            updater.prepare(mine(body), folder, "1.0.0", source=chosen)
    with pytest.raises(UpdateError, match="cannot be read"):
        updater.prepare(mine(body), folder, "1.0.0", source=tmp_path / "gone.zip")
    assert contents(folder) == OLD and started.exists()


def test_our_site_describes_the_release_when_github_does_not_open(monkeypatch):
    import httpx

    def answer(url, **options):
        if url != updater.SPARE:
            raise httpx.ConnectError("closed")
        return httpx.Response(200, json=described(), request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", answer)
    monkeypatch.setattr(updater, "_described_by_pages", lambda: (_ for _ in ()).throw(httpx.ConnectError("closed")))
    assert updater.latest_release().version == "1.2.3"
    monkeypatch.setattr(updater, "_described_by_site", lambda: described(asset={"browser_download_url": "https://evil.example/a.zip"}))
    with pytest.raises(UpdateError, match="GitHub cannot be reached: ConnectError"):
        updater.latest_release()


def test_everything_an_update_can_say_is_translated():
    import json
    import re

    root = Path(updater.__file__).parent
    russian = json.loads((root / "qml/i18n/ru.json").read_text(encoding="utf-8"))
    said = {re.sub(r"\{[^}]*\}", "{}", text).replace("\\\\", "\\") for name in ("updater.py", "ui/bridge/updates.py")
            for text in re.findall(r'(?:UpdateError\(|error = |error or \()f?"((?:[^"\\]|\\.)+)"', (root / name).read_text(encoding="utf-8"))}
    assert len(said) > 20 and not said - set(russian)
