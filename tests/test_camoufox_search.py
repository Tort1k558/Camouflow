"""Camoufox gets its search engines back; a broken or unknown installation is left alone."""
import json

import pytest

from app.core import camoufox_search as search

STUB = {"policies": {"DisableTelemetry": True, "PasswordManagerEnabled": False, "OfferToSaveLogins": False, "SearchEngines": {"Default": "None", "Remove": ["Google"]}}}


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "distribution").mkdir()
    (tmp_path / "defaults/pref").mkdir(parents=True)
    (tmp_path / "camoufox.cfg").write_bytes(b"// first line\ndefaultPref(\"a\", 1);\n")
    (tmp_path / "distribution/policies.json").write_text(json.dumps(STUB), encoding="utf-8")
    return tmp_path


def content(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_turning_on_is_done_once(folder):
    assert search.enable(folder)
    first = content(folder)
    assert search.enable(folder) and content(folder) == first and not [name for name in first if name.endswith(".tmp")]
    text = first["camoufox.cfg"].decode("utf-8")
    assert text.startswith("// first line\n") and text.count(search.START) == 1 and "search-config-v2.json" in text
    assert 'defaultPref("signon.rememberSignons", true)' in text  # a default: the settings of the browser can change it
    assert json.loads(first["distribution/policies.json"]) == {"policies": {"DisableTelemetry": True, "3rdparty": {"Extensions": {search.UBLOCK: search.UBLOCK_RULE}}}}
    assert json.loads(first["distribution/policies.before-camouflow.json"]) == STUB and b"sandbox_enabled" in first["defaults/pref/camouflow.js"]


def test_an_older_addition_is_replaced(folder):
    path = folder / "camoufox.cfg"
    path.write_text(path.read_text(encoding="utf-8") + "\n// ===== CamouFlow: search from the address bar, 0 =====\nold();\n", encoding="utf-8")
    assert search.enable(folder)
    text = path.read_text(encoding="utf-8")
    assert "old()" not in text and text.count("===== CamouFlow: search") == 1 and 'defaultPref("a", 1);' in text


def test_engines_chosen_by_the_person_stay(folder):
    own = {"policies": {"PasswordManagerEnabled": True, "SearchEngines": {"Default": "Mine"}, "3rdparty": {"Extensions": {search.UBLOCK: {"userSettings": []}}}}}
    (folder / "distribution/policies.json").write_text(json.dumps(own), encoding="utf-8")
    assert search.enable(folder) and json.loads((folder / "distribution/policies.json").read_text(encoding="utf-8")) == own


@pytest.mark.parametrize("damage", [lambda f: (f / "camoufox.cfg").unlink(), lambda f: (f / "distribution/policies.json").write_text("{"), lambda f: (f / "defaults/pref").rmdir()])
def test_an_unknown_installation_is_left_alone(folder, damage):
    damage(folder)
    before = content(folder)
    assert not search.enable(folder) and content(folder) == before


def test_no_installation(monkeypatch):
    import camoufox.pkgman

    def missing():
        raise FileNotFoundError
    monkeypatch.setattr(camoufox.pkgman, "launch_path", missing)
    assert not search.enable_installed()


def test_an_installation_that_already_has_search_gets_the_rule(folder):
    search.enable(folder)
    path = folder / "distribution/policies.json"
    path.write_text('{"policies": {"DisableTelemetry": true}}', encoding="utf-8")  # as versions 0.9.3-0.9.6 left it
    assert search.enable(folder) and json.loads(path.read_text(encoding="utf-8"))["policies"]["3rdparty"]["Extensions"][search.UBLOCK] == search.UBLOCK_RULE
    assert json.loads((folder / "distribution/policies.before-camouflow.json").read_text(encoding="utf-8")) == STUB
