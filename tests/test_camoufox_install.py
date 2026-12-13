import sys
import types
from pathlib import Path

import pytest

from app.core import camoufox_install


class FakeVersion:
    def __init__(self, build, version=None):
        self.build, self.version = build, version

    @property
    def full_string(self):
        return f"{self.version}-{self.build}"

    @staticmethod
    def from_path(path):
        return types.SimpleNamespace(is_supported=lambda: True)


@pytest.fixture
def wrapper(monkeypatch, tmp_path):
    state = {"active": None, "installed": [], "fetched": [], "listed": 0, "os": "win", "arch": "x86_64"}

    def launch_path(path):
        if not (Path(path) / "camoufox.exe").exists():
            raise RuntimeError("missing executable")
        return str(Path(path) / "camoufox.exe")

    def add(name, version, build, *, executable=True):
        path = tmp_path / name
        path.mkdir()
        if executable:
            (path / "camoufox.exe").write_bytes(b"")
        row = types.SimpleNamespace(path=path, relative_path=f"browsers/official/{name}",
                                    version=FakeVersion(build, version))
        state["installed"].append(row)
        return row

    class Fetcher:
        def __init__(self, selected_version=None):
            self.selected = selected_version

        def install(self):
            state["fetched"].append(self.selected)
            if state.get("install_fails"):
                return
            add("pinned", self.selected.version.version, self.selected.version.build)

    def list_available_versions(config, include_prerelease=True):
        state["listed"] += 1
        return state.get("available", [])

    pkgman = types.SimpleNamespace(
        launch_path=launch_path, Version=FakeVersion, CamoufoxFetcher=Fetcher, OS_NAME="win",
        AvailableVersion=lambda **values: types.SimpleNamespace(**values),
        RepoConfig=types.SimpleNamespace(get_default=lambda: types.SimpleNamespace(get_arch=lambda: state["arch"])),
        list_available_versions=list_available_versions)
    multiversion = types.SimpleNamespace(
        get_active_path=lambda: state["active"], list_installed=lambda: list(state["installed"]),
        set_active=lambda relative: state.__setitem__("active_relative", relative))
    package = types.ModuleType("camoufox")
    package.pkgman, package.multiversion = pkgman, multiversion
    monkeypatch.setitem(sys.modules, "camoufox", package)
    monkeypatch.setitem(sys.modules, "camoufox.pkgman", pkgman)
    monkeypatch.setitem(sys.modules, "camoufox.multiversion", multiversion)
    state["add"], state["pkgman"] = add, pkgman
    return state


def test_usable_active_build_is_kept_without_download(wrapper):
    row = wrapper["add"]("newer", "159.0", "beta.43")
    wrapper["active"] = row.path
    assert camoufox_install.ensure_camoufox() == row.path
    assert wrapper["fetched"] == [] and "active_relative" not in wrapper


def test_unstartable_active_build_is_replaced_by_pinned_download(wrapper):
    broken = wrapper["add"]("renamed", "159.0", "beta.46", executable=False)
    wrapper["active"] = broken.path
    path = camoufox_install.ensure_camoufox()
    assert path.name == "pinned" and wrapper["active_relative"] == "browsers/official/pinned"
    selected, = wrapper["fetched"]
    assert selected.version.full_string == "152.0.4-beta.30" and selected.is_prerelease is False
    assert selected.url.endswith("/v152.0.4-beta.30/camoufox-152.0.4-beta.30-win.x86_64.zip")
    assert selected.sha256 == "ea52a02fb1cfb1813ef6a326bea03fb2b650c9774143d953a94a27bfc8f10072"
    assert wrapper["listed"] == 0


def test_installed_pinned_build_is_activated_without_download(wrapper):
    wrapper["add"]("renamed", "159.0", "beta.46", executable=False)
    pinned = wrapper["add"]("existing", "152.0.4", "beta.30")
    assert camoufox_install.ensure_camoufox() == pinned.path
    assert wrapper["fetched"] == [] and wrapper["active_relative"] == "browsers/official/existing"


def test_other_platform_resolves_only_the_pinned_release(wrapper):
    wrapper["arch"] = "arm64"
    newest = types.SimpleNamespace(version=FakeVersion("beta.46", "159.0"))
    pinned = types.SimpleNamespace(version=FakeVersion("beta.30", "152.0.4"))
    wrapper["available"] = [newest, pinned]
    camoufox_install.ensure_camoufox()
    assert wrapper["fetched"] == [pinned]
    wrapper["installed"].clear()
    wrapper["available"] = [newest]
    with pytest.raises(RuntimeError, match="not published"):
        camoufox_install.ensure_camoufox()


def test_failed_install_is_reported(wrapper):
    wrapper["install_fails"] = True
    with pytest.raises(RuntimeError, match="could not be installed"):
        camoufox_install.ensure_camoufox()
