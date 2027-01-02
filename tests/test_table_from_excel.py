"""Tables as Excel really saves them."""
import pytest

from app.services.task_inputs import csv_rows

STEPS = [{"action": "start", "_required_inputs": ["page_url", "city"], "_input_labels": {"page_url": "Адрес страницы", "city": "Город"}}, {"action": "goto", "value": "{{page_url}}"}]
WANT = [{"page_url": "https://a.example", "city": "Москва"}, {"page_url": "https://b.example", "city": "Орёл"}]


def table(divider, head=("page_url", "city"), end="\r\n"):
    return "\r\n".join([divider.join(head), *(divider.join((row["page_url"], row["city"])) for row in WANT)]) + end


@pytest.mark.parametrize("coding", ["utf-8", "utf-8-sig", "cp1251", "utf-16"])
@pytest.mark.parametrize("divider", [";", ",", "\t"])
@pytest.mark.parametrize("chosen", [",", ";"])
def test_any_encoding_and_divider(coding, divider, chosen):
    assert [row["inputs"] for row in csv_rows(STEPS, table(divider).encode(coding), chosen)] == WANT


def test_russian_titles_and_empty_lines():
    found = csv_rows(STEPS, table(";", ("Город", "Адрес страницы")[::-1], "\r\n;\r\n\r\n").encode("cp1251"), ",")
    assert [row["inputs"] for row in found] == WANT


@pytest.mark.parametrize("payload, words", [(b"\0\x81\xff", "cannot be read"), ("other;city\r\n1;2".encode(), "must have these columns"), (b"", "must have these columns")])
def test_what_is_not_a_table_is_told(payload, words):
    with pytest.raises(ValueError, match=words):
        csv_rows(STEPS, payload, ";")
