import base64
import hashlib
import io
import json
import zipfile

import pytest

from app.core import extensions as subject

KEY = b"public key of the extension"
CHROME_ID = subject.chrome_id(KEY)
MANIFEST = {"manifest_version": 3, "name": "__MSG_appName__", "version": "1.2", "description": "Plain", "default_locale": "de"}
MESSAGES = json.dumps({"APPNAME": {"message": "Tidy tabs"}})


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(subject, "DATA_ROOT", tmp_path)
    return tmp_path


def package(manifest=MANIFEST, prefix="", **files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        if manifest is not None:
            archive.writestr(prefix + "manifest.json", manifest if isinstance(manifest, str) else json.dumps(manifest))
        archive.writestr(prefix + "_locales/de/messages.json", MESSAGES)
        for name, text in files.items():
            archive.writestr(name, text)
    return data.getvalue()


def field(number, value):
    def varint(n):
        out = b""
        while n > 0x7F:
            out += bytes([n & 0x7F | 0x80])
            n >>= 7
        return out + bytes([n])
    return varint(number << 3 | 2) + varint(len(value)) + value


def crx(archive, key=KEY, identity=None):
    identity = identity or hashlib.sha256(key).digest()[:16]
    header = field(2, field(1, b"google's own key") + field(2, b"s" * 300)) + field(2, field(1, key) + field(2, b"s")) + field(10000, field(1, identity))
    return b"Cr24" + (3).to_bytes(4, "little") + len(header).to_bytes(4, "little") + header + archive


def add(tmp_path, data, name="a.zip"):
    path = tmp_path / name
    path.write_bytes(data)
    return subject.add_from_file(path)


@pytest.mark.parametrize("link,host,identifier", [
    (f"https://chromewebstore.google.com/detail/some-name/{CHROME_ID}?hl=ru", "clients2.google.com", CHROME_ID),
    (f"https://chrome.google.com/webstore/detail/{CHROME_ID}", "clients2.google.com", CHROME_ID), (f" {CHROME_ID} ", "clients2.google.com", CHROME_ID),
    ("addons.mozilla.org/ru/firefox/addon/tidy-tabs/", "addons.mozilla.org", ""),
])
def test_store_links(link, host, identifier):
    url, _, found = subject.store_package(link)
    assert url.startswith(f"https://{host}/") and found == identifier


@pytest.mark.parametrize("link", ["", "hello", "https://example.com/detail/" + CHROME_ID, "https://chromewebstore.google.com/category/extensions",
                                  "https://addons.mozilla.org/firefox/addon", "https://addons.mozilla.org.evil.example/firefox/addon/x/"])
def test_other_links_are_explained(link):
    with pytest.raises(ValueError, match="Paste a link"):
        subject.store_package(link)


def test_chrome_extension_keeps_its_store_id(monkeypatch):
    monkeypatch.setattr(subject, "_download", lambda url, params: crx(package(**{"_metadata/verified_contents.json": "{}"})))
    item = subject.add_from_store(CHROME_ID)
    folder = subject.root() / item["folder"]
    assert base64.b64decode(json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["key"]) == KEY
    assert item["name"] == "Tidy tabs" and item["engines"] == ["cloakbrowser", "native"] and not (folder / "_metadata").exists()
    assert subject.enabled_paths("native") == [str(folder.resolve())] and subject.enabled_paths("camoufox") == []


@pytest.mark.parametrize("data", [b"<HTML>", crx(package(), key=b"another"), crx(package(), identity=b"x" * 16), crx(package())[:40]])
def test_wrong_store_answer_installs_nothing(monkeypatch, data):
    monkeypatch.setattr(subject, "_download", lambda url, params: data)
    with pytest.raises(ValueError):
        subject.add_from_store(CHROME_ID)
    assert subject.items() == [] and [p for p in subject.root().iterdir() if p.is_dir()] == []


@pytest.mark.parametrize("name,manifest,engines", [
    ("a.xpi", {"manifest_version": 2}, ["camoufox"]),
    ("a.zip", {"manifest_version": 2}, ["camoufox", "cloakbrowser"]),
    ("a.zip", {"manifest_version": 3}, ["camoufox", "cloakbrowser", "native"]),
    ("a.zip", {"manifest_version": 3, "background": {"service_worker": "w.js"}}, ["cloakbrowser", "native"]),
    ("a.zip", {"manifest_version": 3, "background": {"scripts": ["b.js"]}, "browser_specific_settings": {"gecko": {"id": "a@b"}}}, ["camoufox"]),
])
def test_each_browser_gets_only_what_it_can_run(tmp_path, name, manifest, engines):
    assert add(tmp_path, package({"name": "A", "version": "1", **manifest}), name)["engines"] == engines


def test_zipped_folder_comments_and_unpacked_folder(tmp_path):
    text = '// comment\n{"manifest_version": 3, "name": "A", "version": "1"}'
    assert add(tmp_path, package(text, prefix="a-main/"))["name"] == "A"
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text('{"manifest_version": 3, "name": "B", "version": "1"}', encoding="utf-8")
    item = subject.add_from_file(source / "manifest.json")
    assert item["name"] == "B" and (source / "manifest.json").exists() and len(subject.items()) == 2


@pytest.mark.parametrize("data,problem", [
    (b"text", "not an extension package"), (package(None), "manifest.json"), (package("{"), "cannot be read"),
    (package({"manifest_version": 1, "name": "A"}), "not supported"), (package({"manifest_version": 3, "name": "A", "theme": {"a": 1}}), "not supported"),
    (package(**{"../evil.js": "x"}), "unsafe"), (package(**{"a/con.js": "x"}), "unsafe"), (package(**{"C:/x.js": "x"}), "unsafe"),
])
def test_bad_files_are_explained_and_leave_nothing(tmp_path, data, problem):
    with pytest.raises(ValueError, match=problem):
        add(tmp_path, data)
    assert [p for p in subject.root().iterdir() if p.is_dir()] == [] and not (tmp_path / "evil.js").exists()


def test_update_keeps_the_switch_and_old_files_until_restart(tmp_path):
    first = add(tmp_path, package())
    subject.set_enabled(first["id"], False)
    second = add(tmp_path, package({**MANIFEST, "version": "2"}))
    assert [(item["version"], item["enabled"]) for item in subject.items()] == [("2", False)] and subject.enabled_paths("native") == []
    assert (subject.root() / first["folder"]).is_dir()
    subject.clean_unused()
    assert not (subject.root() / first["folder"]).exists() and (subject.root() / second["folder"]).is_dir()
    subject.remove(second["id"])
    assert subject.items() == [] and (subject.root() / second["folder"]).is_dir()


def test_damaged_list_does_not_delete_extensions(tmp_path):
    item = add(tmp_path, package())
    (subject.root() / "index.json").write_text("{", encoding="utf-8")
    subject.clean_unused()
    assert subject.enabled_paths("native") == [] and (subject.root() / item["folder"]).is_dir()


def test_missing_or_foreign_folder_is_not_loaded(tmp_path):
    item = add(tmp_path, package())
    subject._save([{**item, "folder": ".."}, {**item, "id": "x", "folder": "gone"}])
    assert subject.enabled_paths("native") == []


def test_glint_receives_extensions():
    from app.core.glint_launch import for_launch
    from app.core.native.configuration import NativeConfiguration

    plain = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False).launch_arguments()
    loaded = for_launch(NativeConfiguration.from_settings({}), proxied=False, headless=False, extensions=("a", "b")).launch_arguments()
    assert not any("extension" in argument for argument in plain)
    assert "--load-extension=a,b" in loaded and "--disable-extensions-except=a,b" in loaded


def test_a_zipped_extension_keeps_its_id_after_an_update(tmp_path):
    ids = []
    for version in ("1.0", "1.1"):
        package = tmp_path / f"wallet-{version}.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"manifest_version": 3, "name": "Wallet", "version": version}))
        item = subject.add_from_file(package)
        manifest = json.loads((subject.root() / item["folder"] / "manifest.json").read_text(encoding="utf-8"))
        ids.append((item["folder"], subject.chrome_id(base64.b64decode(manifest["key"])), manifest["version"]))
    assert ids[0][0] != ids[1][0] and ids[0][1] == ids[1][1] and [i[2] for i in ids] == ["1.0", "1.1"]


def test_data_under_the_former_id_is_brought_once(tmp_path):
    def add(version):
        package = tmp_path / f"w-{version}.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"manifest_version": 3, "name": "Wallet", "version": version}))
        return subject.add_from_file(package)

    first = add("1.0")
    folder = subject.root() / first["folder"]
    (folder / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Wallet", "version": "1.0"}), encoding="utf-8")  # as added before
    place = tmp_path / "browser/Default/Local Extension Settings"
    old = place / subject.path_id(folder.resolve())
    old.mkdir(parents=True)
    (old / "a.log").write_text("seed")
    second = add("1.1")
    assert second["former"] == [old.name]
    key = json.loads((subject.root() / second["folder"] / "manifest.json").read_text(encoding="utf-8"))["key"]
    new = place / subject.chrome_id(base64.b64decode(key))
    assert subject.bring_data(tmp_path / "browser") == 1 and (new / "a.log").read_text() == "seed" and old.exists()
    (new / "a.log").write_text("newer")
    assert subject.bring_data(tmp_path / "browser") == 0 and (new / "a.log").read_text() == "newer"
    assert add("1.2")["former"] == [old.name]


def test_the_lasting_id_differs_between_computers_and_outlives_a_removal(tmp_path, monkeypatch):
    package = tmp_path / "wallet.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"manifest_version": 3, "name": "Wallet", "version": "1"}))

    def key():
        item = subject.add_from_file(package)
        return item["id"], json.loads((subject.root() / item["folder"] / "manifest.json").read_text(encoding="utf-8"))["key"]

    identifier, first = key()
    subject.remove(identifier)
    subject.clean_unused()
    assert key()[1] == first
    monkeypatch.setattr(subject, "root", lambda: tmp_path / "another computer")
    assert key()[1] != first


def test_only_extensions_with_our_id_hide_it_from_pages(tmp_path):
    def manifest(name, **more):
        package = tmp_path / f"{name}.zip"
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"manifest_version": 3, "name": name, "version": "1", **more}))
        item = subject.add_from_file(package)
        return json.loads((subject.root() / item["folder"] / "manifest.json").read_text(encoding="utf-8"))

    files = [{"resources": ["a.js"], "matches": ["<all_urls>"]}, {"resources": ["b.js"], "matches": ["<all_urls>"], "use_dynamic_url": False}]
    assert [entry["use_dynamic_url"] for entry in manifest("ours", web_accessible_resources=files)["web_accessible_resources"]] == [True, False]
    author = base64.b64encode(b"the author's key").decode()
    assert "use_dynamic_url" not in manifest("theirs", key=author, web_accessible_resources=files)["web_accessible_resources"][0]
    assert "web_accessible_resources" not in manifest("none")
    assert manifest("odd", web_accessible_resources=["a.js", 5])["web_accessible_resources"] == ["a.js", 5]


@pytest.mark.parametrize("module", [False, True])
def test_the_welcome_page_is_held_by_a_file_before_the_worker(tmp_path, module):
    background = {"service_worker": "js/worker.js", **({"type": "module"} if module else {})}
    add(tmp_path, package({**MANIFEST, "background": background}, **{"js/worker.js": "// theirs"}))
    folder = subject.Path(subject.enabled_paths("native")[0])
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["background"] == {**background, "service_worker": "js/camouflow-start.js"} and manifest["key"]
    text = (folder / "js/camouflow-start.js").read_text(encoding="utf-8")
    assert text.endswith('import "./worker.js"\n' if module else 'importScripts("./worker.js")\n')
    assert (folder / "js/worker.js").read_text(encoding="utf-8") == "// theirs"
    assert subject.enabled_paths("native") == [str(folder)] and (folder / "js/camouflow-start.js").read_text(encoding="utf-8") == text


def test_an_extension_without_such_a_worker_is_left_alone(tmp_path):
    add(tmp_path, package({**MANIFEST, "background": {"service_worker": "missing.js"}}))
    folder = subject.Path(subject.enabled_paths("native")[0])
    assert json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["background"] == {"service_worker": "missing.js"}


@pytest.mark.parametrize("where,kept", [("permissions", 0), ("optional_permissions", 0), ("host_permissions", 1)])
def test_one_that_changes_the_proxy_stays_out_of_a_profile_with_a_proxy(tmp_path, where, kept):
    item = add(tmp_path, package({**MANIFEST, where: ["storage", "proxy"]}))
    assert len(subject.enabled_paths("native")) == 1
    assert len(subject.enabled_paths("native", None, True)) == kept
    assert subject.guarded(item["id"]) is (not kept)
