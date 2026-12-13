import pytest

from app.services import partners


def test_bundled_list_is_empty_so_the_block_is_hidden_by_default():
    assert partners.PROXY_PARTNERS == []
    assert partners.load_proxy_partners() == []


def test_bundled_list_is_used_when_filled(monkeypatch):
    monkeypatch.setattr(partners, "PROXY_PARTNERS", [{"name": "A", "url": "https://a.example.com"}])
    assert partners.load_proxy_partners() == [{"name": "A", "note": "", "url": "https://a.example.com"}]


def test_valid_entries_are_normalized_and_limited():
    rows = [{"name": f"  Provider   {i} ", "url": f"https://p{i}.example.com/?ref=code", "note": " Residential\nIPs "}
            for i in range(6)]
    loaded = partners.load_proxy_partners(rows)
    assert len(loaded) == partners.MAX_PARTNERS
    assert loaded[0] == {"name": "Provider 0", "note": "Residential IPs", "url": "https://p0.example.com/?ref=code"}
    long = partners.load_proxy_partners([{"name": "n" * 90, "note": "x" * 200, "url": "https://a.example.com"}])
    assert len(long[0]["name"]) == 40 and len(long[0]["note"]) == 80


@pytest.mark.parametrize("url", [
    "http://plain.example.com", "javascript:alert(1)", "file:///C:/Windows/system32/calc.exe",
    "https://user:password@example.com", "https://localhost", "https://", "https://exa mple.com",
    "https://example.com:notaport", "", "ftp://example.com",
])
def test_unsafe_or_malformed_urls_are_rejected(url):
    rows = [{"name": "Bad", "url": url}, {"name": "Good", "url": "https://good.example.com"}]
    assert [row["name"] for row in partners.load_proxy_partners(rows)] == ["Good"]


@pytest.mark.parametrize("rows", ["x", {"partners": []}, [1, None, "a", {"url": "https://a.example.com"}]])
def test_malformed_lists_show_nothing(rows):
    assert partners.load_proxy_partners(rows) == []
