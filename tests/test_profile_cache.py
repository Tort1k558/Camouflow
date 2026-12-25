"""Clearing the cache gives space back and touches nothing that a person would miss."""
import subprocess

import pytest

from app.services import profile_cache


def fill(root, *names, size=1000):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)


KEPT = ("cookies.sqlite", "places.sqlite", "storage/default/site/idb/1.sqlite", "sessionstore.jsonlz4", "glint-device.json", "native/Local State", "native/Default/Network/Cookies", "native/Default/History",
        "native/Default/Local Storage/leveldb/1.log", "native/Default/IndexedDB/a/1", "native/Default/Service Worker/CacheStorage/a/1", "native/Default/Extensions/a/manifest.json", "native/camouflow-session.bin",
        "cloakbrowser/Default/Login Data", "cloakbrowser/Default/Sessions/Tabs_1")
GONE = ("cache2/entries/a", "native/Default/Cache/Cache_Data/f_1", "native/Default/Code Cache/js/a", "native/GrShaderCache/data_1", "cloakbrowser/Default/Cache/Cache_Data/f_1", "cloakbrowser/Default/GPUCache/data_1")


def test_only_caches_go(tmp_path):
    fill(tmp_path, *KEPT, *GONE)
    assert profile_cache.clear([tmp_path, tmp_path / "missing"]) == (6000, 0)
    assert all((tmp_path / name).exists() for name in KEPT) and not any((tmp_path / name).exists() for name in GONE)
    assert profile_cache.clear([tmp_path]) == (0, 0)


@pytest.mark.parametrize("place", ["cache2", "native/Default"])
def test_a_link_is_never_followed(tmp_path, place):
    outside, root = tmp_path / "outside", tmp_path / "profile"
    fill(outside, "entries/mine", "Cache/mine")
    (root / place).parent.mkdir(parents=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(root / place), str(outside)], check=True, capture_output=True)
    assert profile_cache.clear([root]) == (0, 0) and (outside / "entries/mine").exists() and (outside / "Cache/mine").exists()


def test_a_held_file_is_reported(tmp_path):
    fill(tmp_path, "cache2/entries/a", "cache2/entries/b")
    with open(tmp_path / "cache2/entries/a", "rb"):
        assert profile_cache.clear([tmp_path]) == (1000, 1)


def test_sizes_in_words():
    assert (profile_cache.words(5 * 2**20), profile_cache.words(3 * 2**29)) == ("5 MB", "1.5 GB")
