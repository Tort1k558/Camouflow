import json
from pathlib import Path

import pytest

from app.services import partners


def write(tmp_path, payload):
    path = tmp_path / "proxy.json"
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
    return path


def test_bundled_list_is_empty_so_the_block_is_hidden_by_default():
    bundled = Path(__file__).resolve().parents[1] / "partners" / "proxy.json"
    assert partners.DEFAULT_FILE == bundled
    assert json.loads(bundled.read_text(encoding="utf-8"))["partners"] == []
    assert partners.load_proxy_partners() == []
    spec = (bundled.parents[1] / "camouflow.spec").read_text(encoding="utf-8")
    assert '(str(ROOT / "partners" / "proxy.json"), "partners")' in spec


def test_valid_entries_are_normalized_and_limited(tmp_path):
    rows = [{"name": f"  Provider   {i} ", "url": f"https://p{i}.example.com/?ref=code", "note": " Residential\nIPs "}
            for i in range(6)]
    loaded = partners.load_proxy_partners(write(tmp_path, {"partners": rows}))
    assert len(loaded) == partners.MAX_PARTNERS
    assert loaded[0] == {"name": "Provider 0", "note": "Residential IPs", "url": "https://p0.example.com/?ref=code"}
    long = partners.load_proxy_partners(write(tmp_path, {"partners": [{"name": "n" * 90, "note": "x" * 200, "url": "https://a.example.com"}]}))
    assert len(long[0]["name"]) == 40 and len(long[0]["note"]) == 80


@pytest.mark.parametrize("url", [
    "http://plain.example.com", "javascript:alert(1)", "file:///C:/Windows/system32/calc.exe",
    "https://user:password@example.com", "https://localhost", "https://", "https://exa mple.com",
    "https://example.com:notaport", "", "ftp://example.com",
])
def test_unsafe_or_malformed_urls_are_rejected(tmp_path, url):
    path = write(tmp_path, {"partners": [{"name": "Bad", "url": url}, {"name": "Good", "url": "https://good.example.com"}]})
    assert [row["name"] for row in partners.load_proxy_partners(path)] == ["Good"]


@pytest.mark.parametrize("payload", ["not json", "[]", '{"partners": "x"}', '{"partners": [1, null, "a", {"url": "https://a.example.com"}]}'])
def test_malformed_files_show_nothing(tmp_path, payload):
    assert partners.load_proxy_partners(write(tmp_path, payload)) == []
    assert partners.load_proxy_partners(tmp_path / "missing.json") == []
