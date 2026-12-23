"""Install the Camoufox browser build this application was tested with.

The camoufox wrapper downloads the newest upstream browser when none is
installed. Upstream builds may change their layout: v159.0-beta.46 renamed the
executable, which the pinned wrapper cannot start. The app therefore installs
one tested build and never follows the newest upstream release on its own.
"""

from __future__ import annotations

from pathlib import Path

from .engine_download import fetch, preparing

PINNED_VERSION = "152.0.4"
PINNED_BUILD = "beta.30"
PINNED_FULL = f"{PINNED_VERSION}-{PINNED_BUILD}"
# Published assets of the pinned release; other platforms resolve through the release list.
PINNED_ASSETS = {
    ("win", "x86_64"): (
        "https://github.com/daijro/camoucat/releases/download/v152.0.4-beta.30/camoufox-152.0.4-beta.30-win.x86_64.zip",
        "ea52a02fb1cfb1813ef6a326bea03fb2b650c9774143d953a94a27bfc8f10072",
    ),
}


def _install(release) -> None:
    """Install through the wrapper, but with a download that is visible, continues and is checked."""
    from camoufox import pkgman

    fetcher = pkgman.CamoufoxFetcher(selected_version=release)

    def download(file, url):
        fetch("camoufox", url, file, getattr(release, "sha256", None) or "")
        return file

    fetcher.download_file = download
    fetcher.install()


def _usable(path: Path) -> bool:
    """A build is usable when the wrapper supports it and can find its executable."""
    from camoufox import pkgman

    try:
        pkgman.launch_path(path)
        return pkgman.Version.from_path(path).is_supported()
    except Exception:
        return False


def _installed_pinned() -> Path | None:
    from camoufox import multiversion

    for installed in multiversion.list_installed():
        if installed.version.full_string == PINNED_FULL and _usable(installed.path):
            multiversion.set_active(installed.relative_path)
            return installed.path
    return None


def _pinned_release():
    from camoufox import pkgman

    config = pkgman.RepoConfig.get_default()
    asset = PINNED_ASSETS.get((pkgman.OS_NAME, config.get_arch()))
    if asset is not None:
        return pkgman.AvailableVersion(
            version=pkgman.Version(build=PINNED_BUILD, version=PINNED_VERSION),
            url=asset[0], is_prerelease=False, sha256=asset[1])
    for available in pkgman.list_available_versions(config, include_prerelease=False):
        if available.version.full_string == PINNED_FULL:
            return available
    raise RuntimeError(f"Camoufox {PINNED_FULL} is not published for this platform")


def ensure_camoufox() -> Path:
    """Return a usable Camoufox build, installing the pinned one when needed.

    An already active build that starts is kept, so existing installations are
    not replaced. A missing or unstartable active build is replaced by the
    pinned build instead of the newest upstream release.
    """
    from camoufox import multiversion

    with preparing("camoufox"):
        active = multiversion.get_active_path()
        if active is not None and _usable(active):
            return active
        path = _installed_pinned()
        if path is None:
            _install(_pinned_release())
            path = _installed_pinned()
        if path is None:
            raise RuntimeError(f"Camoufox {PINNED_FULL} could not be installed")
        return path
